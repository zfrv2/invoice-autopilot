"""Runs the whole flow and measures it. Usage: python run.py [model.gguf] [number of invoices]"""
import json, sys, time
from collections import Counter
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent / "src"))
from autopilot.flow import LIMIT, Flow, norm
from autopilot.generate import make
from autopilot.read import LocalModel, Patterns, cents

class Saved:
    """Keeps every reading in a file, so that new rules can be tested without reading again."""
    def __init__(self, path):
        self.p = Path(__file__).parent / f"readings_{Path(path).stem}.json"; self.d = json.loads(self.p.read_text()) if self.p.exists() else {}
        self.path, self.m, self.t = path, None, self.d.get("seconds", 0)
    def __call__(self, text):
        if text not in self.d:
            self.m = self.m or LocalModel(self.path); t = time.time()
            try: self.d[text] = self.m(text)
            except json.JSONDecodeError: self.d[text] = None
            self.t += time.time() - t; self.d["seconds"] = self.t; self.p.write_text(json.dumps(self.d, indent=0, ensure_ascii=False))
        if self.d[text] is None: raise ValueError("the model gave no complete answer")
        return self.d[text]

def main(model=None, n=400):
    w = make(n); reader = Saved(model) if model else Patterns()
    f = Flow(":memory:", reader, w.suppliers, w.orders); t = time.time()
    for job, text, _ in w.invoices: f.receive(job, text)
    f.run(); sec = reader.t if model else time.time() - t
    out, stops, wrong, fields, right = Counter(), Counter(), [], Counter(), 0
    stopped_clean = []
    for job, text, tr in w.invoices:
        state, got, reasons = f.db.execute("select state, fields, reasons from job where id=?", (job,)).fetchone()
        got = json.loads(got or "{}"); reasons = json.loads(reasons or "[]")
        try: ok = dict(supplier=norm(got["supplier"]) == norm(tr["supplier"]), number=norm(got["number"]) == norm(tr["number"]), order=norm(got["order"]) == norm(tr["order"]),
                  quantity=got["quantity"] == tr["qty"], unit_price=cents(got["unit_price"]) == tr["unit"], total=cents(got["total"]) == tr["total"], iban=norm(got["iban"]) == norm(tr["iban"]))
        except Exception: ok = dict(document=False)
        right += all(ok.values()); fields.update(k for k, v in ok.items() if not v)
        should_pay = tr["case"] == "clean" and tr["total"] <= LIMIT
        out[(tr["case"], state)] += 1
        if state == "paid" and not should_pay: wrong.append(dict(job=job, case=tr["case"], cents=tr["total"], read=got))
        if state != "paid" and should_pay: stopped_clean.append(dict(job=job, reasons=reasons))
        if state != "paid": stops[reasons[0] if reasons else "?"] += 1
    paid = sum(v for (c, s), v in out.items() if s == "paid"); can = sum(tr["case"] == "clean" and tr["total"] <= LIMIT for *_, tr in w.invoices)
    res = dict(reader=Path(model).name if model else "patterns", invoices=n, seconds_per_invoice=round(sec / n, 3), all_fields_right=right, field_errors=dict(fields),
               paid_automatically=paid, could_be_paid=can, wrong_payments=len(wrong), wrong=wrong[:5], problems=sum(tr["case"] != "clean" for *_, tr in w.invoices),
               problem_euro=round(sum(tr["total"] for *_, tr in w.invoices if tr["case"] != "clean") / 100), stopped_needlessly=len(stopped_clean), needless=stopped_clean[:8],
               by_case={f"{c} / {s}": v for (c, s), v in sorted(out.items())}, first_reason=dict(stops.most_common()), above_limit=sum(tr["case"] == "clean" and tr["total"] > LIMIT for *_, tr in w.invoices))
    return res
if __name__ == "__main__":
    a = sys.argv[1:]; r = main(a[0] if a else None, int(a[1]) if len(a) > 1 else 400)
    p = Path(__file__).parent / f"results_{Path(r['reader']).stem}.json"; p.write_text(json.dumps(r, indent=1)); print(json.dumps(r, indent=1))
