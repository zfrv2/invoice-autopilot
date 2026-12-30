# Invoice Autopilot

**A language model reads invoices, and it has no way to pay them.** Plain code checks each value, pays the clear cases once, and gives the rest to a person with a reason.

![Design](docs/design.svg)

## At a glance
| | |
|---|---|
| **Problem** | Invoices are typed again by hand, and a false bank account can cost a lot |
| **Data** | 400 generated invoices in four layouts and three languages, 150 with a planted problem |
| **Result of the rules** | 175 paid without a person, **0 wrong payments**, all 150 problems stopped (€628,054) |
| **Crash test** | The program is stopped at 12 moments. The payments are the same as without a crash |
| **Tools** | Python, SQLite, Qwen3 through llama.cpp, pytest |

The 400 invoices are read with fixed patterns, so that this test measures the rules alone.

## What stops an invoice
A value that is not in the document. The same supplier, order and total as an earlier invoice. Another bank account in the text or in our records. An unknown supplier. No order, a higher price, or more than was received. Amounts that do not add up. An invoice that was paid already or waits already, even with another spelling. A total above €5,000.

## Reading with open language models
The same 80 invoices, read on 4 processor cores:

| | Qwen3 1.7B, free text | Qwen3 4B, free text | Qwen3 1.7B, strict form | Qwen3 4B, strict form |
|---|---|---|---|---|
| Paid automatically, of 39 allowed | 36 | 26 | 33 | 34 |
| Stopped, although correct | 3 | 13 | 6 | 5 |
| **Wrong payments** | 0 | 0 | 0 | 0 |
| Seconds for each invoice | 10 | 20 | 12 | 22 |

Two mistakes changed the design:

1. **A copy was paid (€790.09).** In the first run, the small model read "ha 39333" as "39333", so the unique key did not match. Now a second rule compares supplier, order and total and ignores the number. All results in the table use this rule. The first run is in `runs/q17_prompt1_first_rules.json`.
2. **The larger model added comments** such as "fmt: 84,15 EUR" to the price. The check stopped those invoices. Now the form allows only digits, points and commas. This helped the larger model (26 to 34). The small one became a little worse (36 to 33), because it now sometimes writes a wrong number. The price and sum rules stop those invoices.

I saw these 80 invoices while I corrected the system. A fair test needs new ones.

## Run it
```
pip install -r requirements.txt
python run.py                          # 400 invoices with fixed patterns, a few seconds
python run.py model.gguf 80            # 80 invoices with an open model
PYTHONPATH=src pytest -q               # eleven tests
```

## Where to look
| File | What it holds |
|---|---|
| `src/autopilot/flow.py` | States, checks, payment, approval by a person |
| `src/autopilot/read.py` | The model and the fixed patterns. Both return the same ten fields |
| `src/autopilot/generate.py` | The invoices and the planted problems |
| `readings_*.json`, `runs/` | Every answer of the models, so new rules can be tested in a second |
| `tests/test_flow.py` | Crash, double payment, invented value, misled model |

## Read more
[Decisions](docs/decisions.md): what was chosen, what was given up, what would change it. [Way to production](docs/production.md): design step by step, size, six quality pillars.

## Limits
The invoices are generated text, not scans. Each has one line. The payment is a row in a table, not a bank transfer. The account numbers start with ZZ, so they can never be real.

## What this is
A demonstration by Zafer Yorgancı, built with the help of AI coding tools. It is not client work and has not run in production.
