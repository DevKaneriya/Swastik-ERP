# Swastik ERP · operator guide

Start with the [sign-in and trading demonstration](../README.md#manual-demonstration).
The screens follow your active membership. Switching companies discards the open
form and its filters. It does not undo a submitted transaction.

## Reconcile the example

1. Use **Reports → Stock**. With no date filter, opening is zero, incoming 100,
   outgoing 30 and closing 70 for the example SKU. A period's opening includes
   earlier movements. Available now is current, not a historic figure; check
   reservations, expired stock and holds if it differs. Choose a warehouse or
   branch to reconcile one location. In-transit stock is on Overview.
2. Open **Sales** in the report selector. Two dispatch lines make up INR 4,500
   net, INR 3,000 cost, zero tax and INR 1,500 margin. For companies with rates configured, net and margin exclude tax and include discounts. The sales period is the
   issue date; the report applies credits to the original lines. The operational
   dashboard instead posts cost at dispatch and shows dispatched unbilled sales.
3. **Receivables** shows amounts still owed to you, **Payables** what you owe.
   Select a source number to inspect it. The period filters issue dates; aging
   is measured today. Credit balances are not positive debts: look for Credit
   due in Invoices. Cash excludes reversed payments. Trial shows posted debit
   and credit activity by account; both totals should match.
4. **Purchases** uses order dates and shows received and billed units. Only
   approved and partly received orders count as outstanding supply. **Forecast**
   compares seven-day average dispatches with yesterday over seven held-out
   days. It needs 21 completed days since first dispatch, uses at most 90, and
   omits today. A gap counts as zero dispatches. No suggestion is shown for
   zero demand, error above half of recent demand, or a worse result than the
   baseline. Enter the supplier lead time. Reorder units cover projected demand
   less available stock and approved supply promised by that horizon. This
   does not place an order and cannot infer lost sales from stockouts.
5. **Attendance** uses clock-in dates. Over 12 hours is a review flag, not an
   overtime rule. **People** summarizes permitted payroll snapshots, not unpaid
   liabilities. **Work** lists overdue open tasks and, for project managers,
   approved costs and budgets. Missing cost fields mean restricted access.
6. Run the report after changing filters. Download CSV, XLSX or PDF for the
   last applied filters. The server rechecks permissions and reads current
   records on download. Store exports securely. Under **Saved views and
   schedules**, save the applied filters under a private name. Daily or weekly
   checks need the report job in the [runbook](RELEASE.md). Notifications
   contain no figures. Reopen the saved view to see live data. Choose Manual
   and save under the same name to stop recurring checks, or remove the view.

## Assistance and review

When the offline assistant is enabled, owners and accountants can ask **Who
still owes us money?**, **Who do we owe?**, **Show sales margin**, **Show
unusual payments** or **Draft reminders**. Questions cover the selected company
across all dates, not any unsaved filters. Follow the source links before
using a result. Unsupported questions return an explanation, not a fabricated
zero. Cash flags amounts above three times the median of at least three
payments; check the reference before acting. Reminders are drafts only.

Under **Supplier bills → Record bill**, optionally select a text-based PDF
(up to five pages) or UTF-8 text, at most 1 MiB. Example, replacing the PO
number with an order in the selected company:

```text
Invoice: RW-203
PO-2026-00001
Due: 2027-01-31
Total: INR 10,000.00
```

Review the order, due date, reference and total, correct missing fields and
tick the review box. **Save** is the posting step. A duplicate active reference
for the supplier or a total different from unbilled receipts blocks posting.
Investigate the source rather than changing figures to bypass the check.
Scans need Windows OCR or manual entry. Only use trusted test files;
the parser is not an antivirus or OCR service.

## If something fails

- **Access denied or missing record:** check the selected company, role and
  project/ticket participation. Never share another person's credentials.
- **Conflict:** reload the source. Check prior allocations, closed periods,
  holds, receipt counts or an already completed action before retrying.
- **Connection lost after Save:** retry the unchanged form before starting a
  new payment. Check the payment register by its reference first if the tab
  was closed. Share the response's X-Request-ID, time and screen with support,
  not passwords, documents or authorization headers.

## Administration and daily work

- **Access.** Owners invite by username under Administration. Give the code
  privately to the intended person. The invitation works once within 48 hours.
  Revoke it if delivery is uncertain. An existing account must use its own
  password. Use Members to deactivate or change a grant. Keep an active owner;
  a second owner is needed to grant the first owner sensitive HR access.
  A branch grant limits sales or warehouse work with a physical location.
  Transfers need both ends in scope. Contacts and the catalogue remain shared.
- **Recovery.** Choose Account security at company selection to revoke a
  refresh session or change a known password. For a forgotten password, an
  operator verifies identity first, then runs
  `uv run python manage.py recovery_code USERNAME` in the backend directory
  in a private terminal. Give the code directly to that person, not in a
  shared log. Choose Forgot password and enter the username, new password and
  code. The code expires after 30 minutes. Changing or resetting the password
  invalidates old access and refresh tokens. Revoking a single refresh session
  alone does not cancel an already issued short-lived access token.
  A browser stays signed in until it has been unused for 30 days (SESSION_DAYS).
  Sign out on shared computers.
- **Catalogue.** Create the units first. In Products download the CSV template,
  enter up to 100 new products and preview. Correct all flagged rows, reselect
  the file, then confirm. Import revalidates every row and never partially
  commits a file. A positive SKU threshold flags low available stock.
- **Sales.** Follow a lead to record an opportunity and next contact date.
  Lose records the reason; Convert links the customer and closes the lead.
  A backorder holds no stock. Confirmation checks stock and credit exposure:
  new commitment plus unpaid debt, undelivered reservations and shipments
  not yet billed. An owner override needs a reason and cannot bypass stock.
  Report a failed delivery without dispatching again. Confirm the retry with
  the carrier reference and proof. Neither operation deducts stock again.
- **Finance.** Credit a returned sale before refunding excess payment. Record
  the refund reference; no external transfer is made. Profit and loss sums
  signed income and expenses. Balance sheet includes all postings through the
  chosen end date and cumulative earnings. Cash flow sums Bank movements by
  counter-account, including payroll and expense payouts. Reversals appear
  on their posting date. Manual accounts contribute according to their assigned type.
- **People.** HR can add department, designation and email. Enter allowances
  and deductions with a reason before preparing a payslip. They apply after
  unpaid calendar-day proration. Exit disables the linked company membership,
  not the person's accounts elsewhere. Transfer ownership first.
- **Work.** Managers can choose a client and due date, then assign tasks by
  milestone. Progress counts completed tasks, including subtasks. Dependencies
  point to older siblings. A task can itself have subtasks at multiple levels. Finish
  children before their parent. Kanban groups the current search page by
  status. Comments are visible to the project team. Ticket internal notes
  are assignee-only; use replies for participants. Upload a new document
  version against the same parent to retain earlier downloads.

## Advanced workflows

Use a separate synthetic company for policy experiments. The reference trade
assumes zero tax, zero discount and no payroll withholding.

### Purchasing and inventory

1. As owner, create a **Quote request** for a SKU, warehouse and quantity. In
   **Supplier offers**, enter a supplier, unit price and lead time for that
   request. Compare totals in Quote requests. **Select** creates one draft PO,
   never an automatic approval. No requests are emailed.
2. Receive stock and record the supplier bill. Under **Finance → Supplier
   returns**, choose the original batch, quantity and reason. This immediately
   posts a debit note at the billed price after discounts and tax. Inventory
   leaves at weighted average cost; any difference goes to Purchase variance.
   Check the reduction in stock, supplier bill outstanding and journal.
   Held units and reservations are protected. A paid bill can become a
   supplier credit; no bank transaction occurs.
3. Owners can add dated prices under **Price lists**. On a sales order choose
   a SKU and click a current list price to copy it. An earlier order keeps
   its price. **Variants → Barcode label** uses Code 128 and falls back to the
   SKU. Use printable ASCII. Product images accept PNG or JPEG up to 1 MiB
   and eight megapixels. Images are re-encoded for private preview.

### Finance and settings

- **Company settings** creates a dated version. The latest effective version
  supplies issuer address, registration, footer and sales tax. Enter 0 to
  override the sales rate; purchases default to 0. Enter the discount and
  tax as percentages, not amounts. Each line rounds the discount first and
  applies a single tax to the remainder. Partial returns use the difference
  between cumulative rounded amounts to avoid losing a cent. Issued documents
  keep their snapshots. This is not a statutory tax return or GST validation.
- **Customer advances** posts Bank against Customer advances. Allocate later
  to an open invoice of the same customer. Allocation moves the liability
  to Receivables, never through Bank twice. Applied advances cannot be voided.
- **Payments → Reconcile a bank statement** accepts a CSV of up to 200
  payments. Match ERP number, bank reference, ISO date, direction (in/out)
  and positive amount. Review every line, then confirm. A mismatch rejects
  the whole file. Unmatch with a reason before reversing a cleared payment.
- **Chart of accounts** adds named accounts under an optional parent of the
  same type. Manual entries pair two custom accounts; Undo posts a linked
  opposite entry. System posting accounts are reserved. On **Overview**,
  select the metric label to see its contributors, then open a source.
- **Monthly budgets** cap approved and paid claims by category. A recurring
  template starts in this or a future month. The local job generates claims
  for review, not payouts. Stop the template to prevent future generation.
  The submitting user cannot approve or reimburse their own claim.

### People, projects and documents

- Add holidays before leave or payroll. Half days split at noon India time;
  choose Afternoon for the second half. HR corrections keep original punches
  and reasons. Unpaid leave reduces calendar-day salary. Breaks reduce worked
  minutes, not base salary. Payroll applies a configurable withholding to
  adjusted pay using the policy effective on the first of the month. Finalizing
  creates a separate withholding liability. Rates are examples, not legal rules.
- Define a project milestone and due date, then select it on a task. A task
  cannot outlast its milestone. Close children and dependencies first. Folder
  names are searchable labels, not additional access grants. A new document
  version inherits its folder and parent. Preview displays images, text or
  the first page of selectable PDF text.
- Reminder preferences control the daily due-work summary. Saving replaces
  your company-specific preferences. Assignment alerts remain separate.
- For supplier bills, JPEG, PNG and image-only PDFs use local Windows OCR.
  Check the reference, PO, due date, discounts, tax and total before saving.
  A scan does not post a transaction. Missing OCR support requires manual
  entry or a selectable PDF. No uploads go to an external recognition service.

