# Decisions

## 1. A fixed workflow, not an agent
**Why:** the steps are known, and the last one moves money. Each step can be tested and shown to an auditor.
**Given up:** flexibility for documents that are not invoices.
**Change it if:** a case needs steps that nobody can list in advance. Even then, the payment step stays as it is.

## 2. The model only reads
**Why:** a model can be wrong, and text in a document can mislead it. So it gets no right that matters. It fills in ten fields.
**Control:** each value must stand in the document, and the code looks for every bank account in the text itself.
**Given up:** invoices with a value that the reading step changes, for example a corrected typing error. They go to a person.

**Form:** amounts may hold only digits, points and commas. This helped the larger model and hurt the small one a little, so the checks stay necessary.

## 3. State in a database table
**Options:** a workflow product, or a table with one row for each invoice.
**Chosen:** a table. It is easy to read, and the payment and the state are saved in one transaction.
**Change it if:** there are many workflows or teams. Then use AWS Step Functions or Temporal, and keep the rules and the key.

## 4. One key for each invoice
Supplier and invoice number, without spaces, signs and capital letters. The database accepts each key only once, so "AL-12345" and "al 12345" cannot both be paid.
**Open:** a supplier who uses a number twice for two real invoices. The second one goes to a person, which is right.
**What went wrong:** a small model read half of a number, so the key was new and a copy was paid. Now a second rule compares supplier, order and total and ignores the number.
**Price of that rule:** two real invoices with the same order and total, for example monthly rent, also wait for a person.

## 5. A limit of €5,000
Above it, a person approves, even if everything matches. 75 correct invoices of 400 wait for that reason.
**Change it if:** the results are good for six months. The company decides, not the software.
