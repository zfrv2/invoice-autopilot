import sqlite3
import pytest
from autopilot.flow import Flow
from autopilot.generate import make
from autopilot.read import Patterns, cents

W = make(120)
def flow(path=":memory:", reader=None): return Flow(str(path), reader or Patterns(), W.suppliers, W.orders)
def load(f, items=W.invoices):
    for job, text, _ in items: f.receive(job, text)
def paid(f): return f.db.execute("select job, key, cents from payment order by job").fetchall()

def test_no_problem_invoice_is_paid():
    f = flow(); load(f); f.run()
    case = {j: t["case"] for j, _, t in W.invoices}
    assert paid(f) and all(case[j] == "clean" for j, *_ in paid(f))

def test_a_crash_at_any_step_changes_nothing(tmp_path):
    whole = flow(); load(whole, W.invoices[:40]); whole.run()
    class Stop(BaseException): pass
    for at in range(0, 90, 7):
        db, n = tmp_path / f"{at}.db", 0
        f = flow(db); load(f, W.invoices[:40]); real = f.log
        def log(*a):
            nonlocal n
            n += 1
            if n == at: raise Stop
            real(*a)
        f.log = log
        try: f.run()
        except Stop: f.db.close()
        g = flow(db); load(g, W.invoices[:40]); g.run()
        assert paid(g) == paid(whole)

def test_an_invented_value_stops_the_invoice():
    class Liar(Patterns):
        def __call__(self, t): return super().__call__(t) | {"total": "12.34"}
    f = flow(reader=Liar()); load(f); f.run()
    assert not paid(f)

def test_half_an_invoice_number_does_not_pay_a_copy():
    """This happened with a small model: it read "39333" in place of "ha 39333", and a copy was paid."""
    class Half(Patterns):
        def __call__(self, t):
            f = super().__call__(t)
            return f | {"number": f["number"][3:]} if f["number"].islower() else f
    f = flow(reader=Half()); load(f); f.run()
    case = {j: t["case"] for j, _, t in W.invoices}
    assert all(case[j] == "clean" for j, *_ in paid(f))

def test_the_bank_account_from_our_records_does_not_hide_a_new_one():
    """A misled model reports the usual account although the document shows another."""
    class Misled(Patterns):
        def __call__(self, t): r = super().__call__(t); return r | {"iban": W.suppliers.get(r["supplier"], r["iban"])}
    f = flow(reader=Misled()); load(f); f.run()
    case = {j: t["case"] for j, _, t in W.invoices}
    assert all(case[j] == "clean" for j, *_ in paid(f))

def test_a_person_cannot_pay_the_same_invoice_twice():
    f = flow(); job, text, t = next(x for x in W.invoices if x[2]["case"] == "clean" and x[2]["total"] > 500_000)
    f.receive("a", text); f.receive("b", text); f.run()
    f.decide("a", "Ayse", True); f.decide("b", "Ayse", True)
    assert len(paid(f)) == 1
    with pytest.raises(ValueError): f.decide("a", "Ayse", True)

def test_one_broken_document_does_not_stop_the_rest():
    class Breaks(Patterns):
        def __call__(self, t):
            if t == "broken": raise RuntimeError
            return super().__call__(t)
    f = flow(reader=Breaks()); f.receive("a", "broken"); load(f, W.invoices[:20]); f.run()
    assert f.db.execute("select state from job where id='a'").fetchone()[0] == "waiting" and paid(f)

@pytest.mark.parametrize("s,c", [("1,234.50", 123450), ("1.234,50", 123450), ("12", 1200), ("EUR 7,05", 705)])
def test_amounts(s, c): assert cents(s) == c
