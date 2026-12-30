# From experiment to production: invoices

The rules and the workflow are ready to be tested on old invoices. Reading and the bank connection are the open parts.

## The design, step by step

1. The mailbox saves the original document. It is never changed.
2. The invoice gets a number and the state "received".
3. OCR gives the text. The model fills in ten fields.
4. Code checks that each value stands in the document.
5. Code compares the order, the receipt and the bank account in our records.
6. All good and below the limit: the payment order is written once, with a unique key.
7. Anything else goes to a work list. A person approves or rejects, and the name is stored.

## Size, calculated

| Fact | Value |
| --- | --- |
| Invoices a month | 20,000 |
| Reading time, measured | 22 s each |
| Computer time a month | 124 hours |
| Busiest day, 2,000 invoices | 12.4 hours |
| The same on four machines | 3.1 hours |

## Next three steps

1. Read 500 old invoices with known results
2. Run silently for one month end next to the team
3. Start with two suppliers and a limit of €500

## Review with the six pillars of the AWS Well-Architected Framework

| Pillar | Shown in this work | Needed for production |
| --- | --- | --- |
| **Operations** | Log of every step | Daily check: paid sum equals approved sum |
| **Security** | Model has no right to pay | Two people for a changed bank account |
| **Reliability** | Crash test at 12 moments | Outbox for the bank, queue for reading |
| **Performance** | Reading is the slow part | More readers side by side |
| **Cost** | Open model, no price for each page | Compare with a hosted reading service |
| **Sustainability** | Small model | Fixed patterns for the ten largest suppliers |
