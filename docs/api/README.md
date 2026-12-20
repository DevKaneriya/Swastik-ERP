# Swastik API through P11

[Swagger UI](http://127.0.0.1:8000/api/v1/docs/) and [OpenAPI](http://127.0.0.1:8000/api/v1/schema/)
are generated from the DRF views. All paths below start at `/api/v1/`.
The [Postman collection](Swastik.postman_collection.json) is optional. Use
Collection Runner on an **empty local demo** with username and password supplied
as private local variables and cookies enabled. It writes real demo orders, uses
the first active company and branch, and assigns fresh keys on each send.
Do not export populated variables. For an isolated repeatable demo use the
[automated browser test](../../README.md#tests-and-api) instead.

## Authentication

- GET health/ returns 200 and `{"status":"ok"}`. This is a liveness probe.
- GET auth/csrf/ sets a cookie and returns a masked csrf value. Preserve cookies
  and send that value in X-CSRFToken on POST auth/login/ with username and
  password as JSON. Get a fresh CSRF value after login because the secret rotates.
- The access token returned in JSON is kept in Angular memory. Send it as
  `Authorization: Bearer <access>`. GET auth/me/ returns the identity.
  GET companies/ returns active company memberships with id, code, name and role.
- POST auth/refresh/ with CSRF and the HttpOnly refresh cookie to rotate it and
  get another access token. POST auth/logout/ with CSRF revokes the refresh
  token and clears its cookie. Existing short-lived access tokens expire normally;
  each request still checks the current user, membership and role. Cookies are
  Secure outside debug mode. Auth routes are throttled locally (30/minute per IP).
- Session authentication remains available for the DRF browsable API. Sign out
  of that session separately. Missing credentials now give 401, not P1.1's 403.

## Company access

Prefix each resource with `companies/{company_id}/`. The URL identifies the
company, never a submitted owner or a role embedded in a token. Each related ID
must be valid for that company. Sales and warehouse memberships may be limited to one branch. This limits physical documents, inventory and exports; both ends of a transfer must be in scope. Products and permitted contact records remain company-wide.

| Role | Allowed work |
|---|---|
| Owner | Manage masters, draft and approve purchases, sell and fulfil orders, inspect costs, approve transfers and quotes, manage billing and journals |
| Sales | Manage customers, draft/confirm/cancel sales, read shipments, catalogue and availability; no purchase data or cost |
| Warehouse | Read operational orders without prices, receive, dispatch, confirm delivery, manage batches, returns and transfer legs without costs |
| Accountant | Read masters, orders, receipts, shipments, balances and costs; issue bills and invoices, settle payments, review expenses and lock periods |
| HR | Manage employees, attendance, leave and payroll preparation |
| Manager | Create and manage projects, review assigned time and export managed project costs |
| Employee | See own people records, submit attendance, leave and expenses, participate in assigned work |

HR access is opt-in for other roles. Payroll finalization and payout require
both an owner/accountant membership and explicit HR access. Project membership
or ticket participation governs private files even for owners.

Paginated registers accept search, ordering, page and page_size (25 by default, at most 100).
Use active=true on masters, status on orders and warehouse or variant IDs on balances.
GET collection or detail, POST to create, PATCH to edit, POST {id}/archive/ for masters.
Archiving blocks new use and keeps history. Product creation takes name, sku, unit.
Additional variants take product, sku, unit. Units are whole only.

## Example order flow

Replace IDs with those returned by the company resources. POST purchase-orders/:

```json
{"supplier":1,"warehouse":1,"lines":[{"variant":1,"quantity":"100","unit_price":"100.00"}]}
```

For sales-orders/ use customer instead of supplier. Draft PATCH with lines
replaces the whole set, not a single line. The address and agreed unit prices
are copied to the order. A draft number is unique within company, document type
and financial year. Set FINANCIAL_YEAR_START_MONTH (default 4) before use.

Use an **Idempotency-Key** header for every order action and delivery confirmation.
It is optional for draft creation. Use a new key for a new operation and reuse
the identical key, path and body if the response is lost. A changed request
with the same company, actor, action and key is rejected with 409.

- POST purchase-orders/{id}/approve/ with {}. To reject a draft use reject/
  with a reason. Cancel untouched orders with cancel/. Close a partially
  received order with close/ and a reason.
- POST purchase-orders/{id}/receive/ with the **order line ID**, not a variant ID:

```json
{"lines":[{"order_line":1,"quantity":"60"}]}
```

- POST sales-orders/{id}/confirm/ reserves all lines or none. Use dispatch/
  with the same line format, referencing sales lines. Use cancel/ to release
  outstanding reservations. POST shipments/{id}/deliver/ confirms delivery.
- GET receipts/, shipments/, inventory/balances/ and inventory/movements/
  for the resulting documents and signed movements. Reservations and delivery confirmation do not move physical stock.
  Receipts, dispatches, transfers, returns and count variances do. Incoming stock updates the moving weighted average;
  dispatch snapshots the current average. Zero stock resets that average.

Errors: 400 invalid fields or missing key, 401 invalid credentials, 403 denied
role or CSRF, 404 inaccessible company or record, 409 conflicting action,
429 throttling. For example, shortages use code `insufficient_stock`.

## P5–P9 examples

Use the same company prefix and bearer token. Every new POST needs an
`Idempotency-Key`: reuse it for a retry of the same request only. Replace
illustrative IDs with the IDs returned in that company. Creation returns 201
with id and, where applicable, number; named actions return 200.

| POST path | Example JSON |
| --- | --- |
| invoices/ or supplier-bills/ | `{"order":1,"due_date":"2027-01-10"}` |
| payments/ | `{"reference":"WIRE-101","amount":"2000.00","allocations":[{"invoice":1,"amount":"2000.00"}]}` |
| payments/1/reverse/ | `{"reason":"Duplicate bank entry"}` |
| lots/1/hold/ | `{"held":2}` |
| transfers/ | `{"lot":1,"destination":2,"quantity":3}` |
| transfers/1/approve/ then transfers/1/send/ | `{}` each |
| transfers/1/receive/ | `{"counted":3}` |
| returns/ then credit-notes/ | `{"pick":1,"quantity":2,"quarantine":1,"reason":"Damage"}` then `{"returned":1}` |
| counts/ | `{"lot":1,"expected":10,"counted":9,"reason":"Physical count"}` |
| quotes/ | `{"customer":1,"warehouse":1,"expires":"2027-01-10","lines":[{"variant":1,"quantity":2,"unit_price":"150"}]}` |
| quotes/1/approve/ then quotes/1/convert/ | `{}` each |
| expenses/ | `{"description":"Fuel","amount":"120.00","project":1}` |
| employees/ | `{"name":"Casey","username":"staff","staff_number":"E1","monthly_salary":"30000"}` |
| leave/ | `{"employee":1,"start":"2026-06-03","end":"2026-06-04","paid":false}` |
| leave/1/approve/ then payslips/ | `{}` then `{"employee":1,"month":"2026-06-01"}` |
| projects/ | `{"name":"Stock check","budget":"500","members":"staff"}` |
| documents/ | `{"project":1,"name":"check.txt","content":"SGVsbG8="}` |

GET invoices/1/pdf/, journals/dashboard/, journals/aging/, picks/,
projects/export/ and documents/1/download/ require the same authentication
as on-screen records. Upload one parent (project or ticket) and base64 content
for a PDF, PNG or UTF-8 text file up to 1 MiB. There is no public file URL.
See [integration examples](../../backend/tests/integration/test_release.py)
for complete sequences, invalid requests and permissions.

## Reports and optional assistance

Use the same company prefix. GET reports/?kind=receivables returns the company,
as_of date, applied filters, source path, results, message and totals. Other
kinds: payables, sales, purchases, stock, forecast, cash, trial, attendance,
people, work. The source column supplies a search term for the indicated path.
Use inclusive start/end dates (YYYY-MM-DD, IST) on transaction reports, party
on billing/purchases, sku on purchases/stock/forecast, warehouse and branch IDs
on stock/forecast, lead in days on forecast. Append download=csv, xlsx or pdf.
The server always reruns the same permission checks. Reports return the entire
filtered dataset and are intended for small-company workloads.

- POST reports/ask/ with `{"question":"Who still owes us money?"}`. Owners
  and accountants only. Disabled and unsupported requests return an explanation
  without financial data. No idempotency key is required for read-only tools.
- POST reports/draft/ with multipart field file. Review missing fields and
  duplicate warnings before submitting order, supplier_reference, due_date and
  reviewed_total to supplier-bills/ with a new idempotency key. No posting
  takes place in extraction.
- POST reports/saved/ with
  `{"name":"Open debt","filters":{"kind":"receivables"},"frequency":"weekly"}`
  to upsert by membership and name. Use manual, daily or weekly. GET the same
  route to list your own views. DELETE reports/{id}/forget/ removes one.
  These preference writes do not post business transactions.
- [Reporting tests](../../backend/tests/integration/test_reporting.py) demonstrate
  permission denials, duplicate detection, held-out forecast checks and exports.

## Catalogue extensions

Use the same CSRF handshake as login for POST auth/accept/ (code, password)
and auth/reset/ (username, code, replacement). Authenticated accounts can
GET auth/sessions/, POST auth/sessions/{id}/revoke/ and POST auth/password/
(current, replacement). The following paths are company-relative:

- Owners: POST invitations/ with username, role and optional branch;
  invitations/{id}/revoke/; members/{id}/change/ with role, active, hr_access
  and optional branch. GET audit-events/ or audit-events/export/ with search.
- POST products/import/ with csv and confirm (default false). Supply header
  name,sku,unit,category,brand. Check valid, created and results, not just HTTP 200.
- POST leads/{id}/follow/ with notes and optional follow_up, or lose/ with notes.
  Use sales-orders/{id}/backorder/ or override/ (owner reason required).
  POST shipments/{id}/failed/ with reason, or deliver/ with optional
  carrier_reference and proof. POST refunds/ with invoice, amount and reference.
- GET reports/?kind=profit_and_loss, balance_sheet or cash_flow. Balance sheet
  accepts end only; other statements accept start and end. Downloads use the
  same finance checks. Dates are inclusive.
- POST employees/{id}/exit/. Payslips accept allowance, deduction and
  adjustment_reason. GET project-clients/ returns active names and IDs for
  managers and owners. Tasks accept parent, priority, milestone and depends_on.
  POST tasks/{id}/comment/ with text. POST ticket-messages/ with ticket,
  text and internal. Set previous on documents/ to link an earlier version.
  Supply a fresh Idempotency-Key per business command, reusing it on retries.

## Advanced endpoints

All examples use /api/v1/companies/{company_id}/ and synthetic IDs. Supply
Idempotency-Key for posting commands, including detail actions. Read registers
with GET. Examples of POST bodies:

| Path | JSON |
|---|---|
| policies/ | `{"effective":"2027-01-01","address":"Main road","tax_label":"Example","tax_rate":"5","withholding_rate":"2"}` |
| rfqs/ | `{"warehouse":1,"variant":1,"quantity":10,"deadline":"2027-12-01"}` |
| offers/ | `{"request":1,"supplier":1,"price":"100","lead_days":3}` |
| offers/1/select/ | `{}` creates one draft PO |
| prices/ | `{"name":"Retail","variant":1,"effective":"2027-01-01","amount":"150"}` |
| invoices/ | `{"order":1,"due_date":"2027-01-10","discount_rate":"10","tax_rate":"5"}` |
| debit-notes/ | `{"lot":1,"quantity":2,"reason":"Wrong colour"}` |
| advances/ | `{"customer":1,"reference":"PRE-1","amount":"50"}` |
| advances/1/allocate/ | `{"invoice":1,"amount":"20"}` |
| payments/1/reconcile/ | `{"bank_reference":"B01","cleared_on":"2026-12-20","amount":"100"}` |
| payments/statement/ | `{"csv":"number,bank_reference,cleared_on,direction,amount\nPAY-2026-00001,B01,2026-12-20,in,100","confirm":false}` |
| accounts/ | `{"name":"Fixtures","kind":"asset"}` |
| manual-entries/ | `{"debit":1,"credit":2,"amount":"100","reason":"Contribution"}` |
| budgets/ | `{"month":"2027-01-01","category":"Travel","amount":"500"}` |
| recurring-expenses/ | `{"month":"2027-01-01","category":"Travel","description":"Bus pass","amount":"100"}` |
| holidays/ | `{"name":"Office holiday","date":"2027-02-01"}` |
| attendance/1/correct/ | `{"start":"2027-02-02T08:00:00+05:30","end":"2027-02-02T16:00:00+05:30","break_minutes":30,"reason":"Missed break"}` |
| milestones/ | `{"project":1,"name":"Launch","due":"2027-04-01"}` |
| preferences/ | `{"tasks":true,"tickets":true,"leads":false}` |

Bank CSV confirmation revalidates the full file; inspect valid, created and
results. A preview alone writes nothing. Other detail commands: unmatch with
reason on payments, undo on manual entries, stop on recurring expenses.
Leave accepts half_day and afternoon flags. Tasks accept target (milestone
ID); documents accept folder. Photos accept product, name and base64 content.

GET variants/1/label/, photos/1/download/, documents/1/preview/ (PDF text),
invoices/1/reminder/ (unsent EML), invoices/1/collection/ (draft JSON),
shipments/1/manifest/ and journals/dashboard/?metric=gross_profit.

