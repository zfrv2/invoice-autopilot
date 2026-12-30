"""The workflow. The steps are fixed, so this is plain code with a state table, not an agent.

received -> read -> checked -> paid
                            -> waiting for a person -> paid | rejected
Each step is saved before the next one starts, so a crash continues where it stopped and nothing is paid twice.
"""
import json
import re
import sqlite3
from datetime import datetime, timezone

from .read import cents

LIMIT = 500_000   # cents. Above this, a person approves, even if everything matches.
DDL = """
create table if not exists job(id text primary key, text text not null, state text not null, fields text, reasons text, invoice text, tries int default 0);
create table if not exists payment(key text primary key, job text unique not null, supplier text, iban text, cents int, by_whom text);
create table if not exists audit(at text, job text, step text, detail text);
"""


def norm(s: str | None) -> str:
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


class Flow:
    def __init__(self, path: str, reader, suppliers: dict, orders: dict):
        self.db = sqlite3.connect(path, isolation_level=None)
        self.db.executescript(DDL)
        self.reader, self.suppliers, self.orders = reader, suppliers, orders

    def log(self, job: str, step: str, detail: str = "") -> None:
        self.db.execute("insert into audit values (?,?,?,?)", (datetime.now(timezone.utc).isoformat(timespec="seconds"), job, step, detail))

    def receive(self, job: str, text: str) -> None:
        if self.db.execute("insert or ignore into job(id, text, state) values (?,?,'received')", (job, text)).rowcount:
            self.log(job, "received")

    def run(self) -> None:
        """Does all open work. Safe to call at any time, also after a crash."""
        for (job,) in self.db.execute("select id from job where state in ('received','read') order by id").fetchall():
            while self.step(job):
                pass

    def step(self, job: str) -> bool:
        text, state, fields, tries = self.db.execute("select text, state, fields, tries from job where id=?", (job,)).fetchone()
        if state == "received":
            try:
                got = self.reader(text)
            except Exception as e:                      # one bad document must not stop the others
                if tries >= 2:
                    self._wait(job, [f"could not be read: {type(e).__name__}"])
                    return False
                self.db.execute("update job set tries=tries+1 where id=?", (job,))
                return True
            self._save(job, "read", fields=json.dumps(got), invoice=self.key(got))
            return True
        if state == "read":
            f = json.loads(fields)
            reasons = self.check(text, f, job)
            if reasons:
                self._wait(job, reasons)
            else:
                self._pay(job, f, "automatic")
        return False

    def check(self, text: str, f: dict, job: str = "") -> list[str]:
        """All reasons to stop. An empty list means that the invoice may be paid without a person."""
        out = []
        for k in ("number", "total", "net", "vat", "unit_price", "iban", "supplier"):     # a value that is not in the document is invented
            if not f.get(k) or norm(str(f[k])) not in norm(text):
                out.append(f"{k} is not in the document")
        if out:
            return out
        try:
            unit, net, vat, total = (cents(f[k]) for k in ("unit_price", "net", "vat", "total"))
        except ValueError:
            return ["an amount could not be understood"]
        found = {norm(x) for x in re.findall(r"\bZZ\d{18}\b", text)}
        if found != {norm(f["iban"])}:
            out.append("the document shows another bank account")
        known = next((s for s in self.suppliers if norm(s) == norm(f["supplier"])), None)
        if not known:
            out.append("unknown supplier")
        elif norm(self.suppliers[known]) != norm(f["iban"]):
            out.append("bank account differs from our records")
        po = self.orders.get((f.get("order") or "").upper())
        if not po:
            out.append("no matching purchase order")
        else:
            if known and po["supplier"] != known: out.append("order belongs to another supplier")
            if unit > po["unit"] * 1.02: out.append("price is higher than ordered")
            if (f.get("quantity") or 0) > po["received"]: out.append("more invoiced than received")
        if abs((f.get("quantity") or 0) * unit - net) > 2 or abs(net + vat - total) > 2:
            out.append("the amounts do not add up")
        if self.db.execute("select 1 from payment where key=?", (self.key(f),)).fetchone():
            out.append("this invoice was already paid")
        elif self.db.execute("select 1 from job where invoice=? and id<>? and state='waiting'", (self.key(f), job)).fetchone():
            out.append("the same invoice already waits for a person")
        elif self._twin(job, f, total):
            out.append("same supplier, order and total as an earlier invoice")
        if total > LIMIT:
            out.append("above the approval limit")
        return out

    def _twin(self, job: str, f: dict, total: int) -> bool:
        """A second look for copies. The key fails if the model reads only half of the invoice number, so this one ignores the number."""
        for (g,) in self.db.execute("select fields from job where id<>? and state in ('paid','waiting') and fields is not null", (job,)):
            g = json.loads(g)
            try:
                if (norm(g.get("supplier")), norm(g.get("order")), cents(g["total"])) == (norm(f["supplier"]), norm(f.get("order")), total):
                    return True
            except (KeyError, TypeError, ValueError):       # a half-read invoice cannot be compared
                continue
        return False

    @staticmethod
    def key(f: dict) -> str:
        return f"{norm(f.get('supplier'))}:{norm(f.get('number'))}"

    def _pay(self, job: str, f: dict, by: str) -> None:
        """The payment, the state and the log are written together or not at all. The key makes a second payment impossible."""
        self.db.execute("begin immediate")
        try:
            self.db.execute("insert into payment values (?,?,?,?,?,?)", (self.key(f), job, f["supplier"], f["iban"], cents(f["total"]), by))
            self.db.execute("update job set state='paid' where id=?", (job,))
            self.log(job, "paid", by)
            self.db.execute("commit")
        except sqlite3.IntegrityError:
            self.db.execute("rollback")
            self._wait(job, ["this invoice was already paid"])

    def _wait(self, job: str, reasons: list[str]) -> None:
        self._save(job, "waiting", reasons=json.dumps(reasons))

    def _save(self, job: str, state: str, **cols) -> None:
        sets = ", ".join(f"{c}=?" for c in cols)
        self.db.execute(f"update job set state=?, {sets} where id=?", (state, *cols.values(), job))
        self.log(job, state, next(iter(cols.values())))

    def decide(self, job: str, person: str, approve: bool) -> None:
        state, fields = self.db.execute("select state, fields from job where id=?", (job,)).fetchone()
        if state != "waiting":
            raise ValueError("this invoice does not wait for a decision")
        if approve:
            if not fields:
                raise ValueError("an unread invoice cannot be approved")
            self._pay(job, json.loads(fields), person)
        else:
            self._save(job, "rejected", reasons=json.dumps([f"rejected by {person}"]))
