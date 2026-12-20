# Swastik ERP

**Enterprise resource planning for trading and distribution businesses**  
Repository: `swastik-erp` · Project brief v1.0 · Status: planned · First task: P1.1

> Place this file at the repository root. Read sections 1–3 before writing code. Use the module catalogue as a reference during development. A listed feature is a requirement, not evidence that it has been implemented.

## 1. What I want to build

I want to run the day-to-day operations of a small business in one application. A buyer can order stock, a warehouse operator can receive it, a salesperson can promise only what is available, and an accountant can trace a payment to the original order. I want to open any of these records and see how it connects to the others.

I want to be able to explain every important decision. For each feature I should know who uses it, which records change, what can go wrong, and which test proves it works. Keep this a standalone project with its own repository, database, branding and sample data.

**First usable release:** one company, one branch, one warehouse, several users. Complete a purchase, receipt, sale, delivery, invoice and partial payment. See remaining stock and money owed. Then introduce more locations, reporting, HR, collaboration and optional AI.

**Default decisions I can change later**

- Start with finished goods bought for resale. No factory planning, raw material conversion or assembly in the first release.
- Use INR as the demo currency, Asia/Kolkata for display and UTC for stored timestamps. One base currency per company. Use a configurable financial year.
- Begin with whole units and a tax-free synthetic example. Later add measured quantities, taxes and discounts. Keep the original unit price, tax and discount snapshots on issued documents.
- Use one company in the first interface. Include company ownership on business records from the first migration. Multi-company switching comes after isolation tests.
- Keep payroll, invoicing and tax rules configurable. Examples are for development. Statutory filing, jurisdiction-specific payroll and compliance require separate verification before real use.
- Use free, locally runnable components wherever practical. No paid AI account, external API, cloud hosting or Docker required for the first workflow.

## 2. Start here

### P1.1 — First development session

1. Inspect the repository. If empty, create the backend, README, environment example and Git ignore file. Preserve existing work.
2. Use Python with uv, Django, Django REST Framework (DRF), PostgreSQL and pytest-django. Choose compatible supported releases, record versions and commit the lockfile. No Redis or frontend needed yet.
3. Create a custom User based on AbstractUser **before the first migration**. Add Company, Branch and Membership. Use Django groups for the initial company roles only if membership-specific permissions are still enforced. A simple role field on Membership is sufficient initially.
4. Add migrations, admin screens and a repeatable local-only `seed_demo` command. Seed two synthetic companies for isolation tests, one branch each and one owner per company. Read initial passwords from local environment variables.
5. Add `GET /api/v1/health/` with a minimal status response and `GET /api/v1/companies/` listing active memberships only. Use Django session authentication for the initial admin and API smoke test. Add JWT in P1.2.
6. Run migrations and tests against PostgreSQL. Demonstrate that an anonymous caller is denied, a user sees only their company, an inactive membership grants nothing and running the seed twice creates no duplicates.
7. Document the actual Windows PowerShell setup and test commands. Stop after this milestone and explain the schema, access checks and tests.

### Prompt to start in Codex or Claude Code

```text
Read PROJECT_CONTEXT.md and inspect the repository. Implement P1.1 only.
Describe the smallest design first, then make the changes and run the checks.
Keep the code understandable and explain each relationship in plain English.
Report files changed, exact setup commands, test outcomes and any unverified work.
Update docs/PROGRESS.md with the completed work and the next task. Do not publish or push.
```

## 3. Build order and completion gates

| Phase | Work in order | Proof before moving on |
|---|---|---|
| P1 Foundation | P1.1 above. P1.2 login, refresh, logout, company context, role checks. P1.3 Angular shell, company screen, API schema. | Two users see different authorized data. A forbidden API call fails even if made outside the UI. |
| P2 Master data | Products, variants, units, warehouses, suppliers, customers, document numbering | Create and search a SKU. Reject duplicates in the same company. Archive it without losing history. |
| P3 Purchasing | Purchase orders, approval, partial receipts, stock movements and balances | Receive 60 then 40 against 100 ordered. A duplicate request cannot add stock twice. |
| P4 Sales | Sales orders, stock reservations, cancellations, partial dispatch, delivery | Two simultaneous orders cannot reserve the same last item. Cancelling restores availability. |
| P5 Billing | Invoices, supplier bills, payments, allocations, PDF export, operational dashboard | Complete the example in section 4. Outstanding balances reconcile. **First usable release.** |
| P6 Inventory depth | Multiple locations, transfers, returns, reconciliation, batches, expiry, barcodes, quality holds | Trace a returned batch to its receipt. A transfer conserves total stock. |
| P7 Finance and CRM | Leads, quotes, expenses, approvals, double-entry accounting, aging reports | Convert a quote once. Trace a posted invoice to a balanced journal and reverse it safely. |
| P8 People | Employees, attendance, leave and payroll | Approved leave affects payable days once. An employee cannot read a colleague's payslip. |
| P9 Operations | Projects, tasks, support, documents, notifications, exports and company switching | A restricted attachment stays private. A company switch clears previous data. |
| P10 Intelligence | Reporting, optional AI assistant, extraction and forecasting experiments | Answers link to permitted records. Unsupported answers say what evidence is missing. |
| P11 Release | Profiling, end-to-end tests, backups, restore rehearsal, deployment, developer and user guides | A clean installation reproduces the demo and the restore recovers matching balances. |

Test, document and check permissions during **every** phase. Introduce features only as their phase needs them.

## 4. Reference workflow and acceptance example

Use fictitious company **Demo Traders**, Main warehouse, one supplier and one customer. Product `BOTTLE-750` costs ₹100 and sells for ₹150. Opening stock is zero. No discounts, freight or taxes. Sell 30 units, dispatch 20 first, then 10.

| Action | On hand | Reserved | Available | Customer owes |
|---|---:|---:|---:|---:|
| Approve PO for 100 | 0 | 0 | 0 | ₹0 |
| Post receipt for 60 | 60 | 0 | 60 | ₹0 |
| Post remaining 40 | 100 | 0 | 100 | ₹0 |
| Confirm sale and reserve 30 | 100 | 30 | 70 | ₹0 |
| Dispatch 20 | 80 | 10 | 70 | ₹0 |
| Dispatch last 10 | 70 | 0 | 70 | ₹0 |
| Issue one invoice for 30 × ₹150 | 70 | 0 | 70 | ₹4,500 |
| Receive and allocate ₹2,000 | 70 | 0 | 70 | ₹2,500 |
| Receive and allocate final ₹2,500 | 70 | 0 | 70 | ₹0 |

Expected inventory cost is ₹7,000. Revenue is ₹4,500, cost of goods sold ₹3,000 and gross profit ₹1,500. A separate supplier bill for 100 × ₹100 creates ₹10,000 payable until settled. A receipt changes stock. A bill changes the amount payable. Keep these events separate.

**Traceability:** click a payment to see allocations, invoices, delivery lines, sales order, matching stock movements and original purchase receipts. Where lots are mixed, show the applicable batches or costing history without inventing an exact physical source.

**Failure cases to demonstrate**

- Cancel 10 unshipped units after the first dispatch. Release 10 reservations, keep 80 on hand and allow invoicing only 20.
- Try to receive 41 after receiving 60 against 100. Reject the whole request and preserve the first receipt.
- Submit the same payment twice with the same request key. Return the first result and record one payment.
- A customer returns two units after full payment. Inspect both. Restock one and quarantine one. Issue a ₹300 credit note when approved and track refund or credit separately. Do not rewrite the original invoice.

## 5. Functional catalogue — 30 modules

Each row describes a feature area, not a separate application or service. Build the basic version first. Add the later features as the workflows mature.

| # | Module | What users can do | Rule or acceptance check |
|---|---|---|---|
| 01 | Authentication | Owner setup, invitation, sign-in, JWT refresh, logout, password reset, active sessions and revocation | Expired invitations and revoked refresh tokens cannot be reused. |
| 02 | Users and roles | Invite, deactivate, assign company roles, restrict branch access, inspect effective permissions | Preserve the last active owner. A role change applies on the next request. |
| 03 | Organization | Company profile, logo, addresses, branches, departments, designations, working calendar | Only active memberships can select a company. Validate related records belong to it. |
| 04 | Employees | Staff number, onboarding, contact information, manager, employment history, documents, exit checklist | An employee can exist without login access. Leaving staff lose access while history remains. |
| 05 | Attendance | Clock in/out, shifts, breaks, late flags, overtime, correction requests, monthly summary | Reject overlapping shifts. Handle overnight shifts by elapsed time. Preserve original punches. |
| 06 | Leave | Types, allowances, holidays, half days, requests, approvals, cancellations, balances | Prevent overlapping approved leave and deduct days once. Restore approved cancellations. |
| 07 | Payroll | Salary structures, allowances, deductions, attendance inputs, preview, approval, payslips, payout status | One finalized slip per employee and period. Freeze inputs. Use an adjustment for a later correction. |
| 08 | Products | Categories, brands, units, SKUs, variants, images, barcode labels, price lists, CSV import | Each sellable variant has its own company-unique SKU. Prior invoice prices survive a price edit. |
| 09 | Inventory | Opening balances, receipts, reservations, releases, dispatch, stock counts, batch expiry, damage, low-stock thresholds | All changes cite a source document. Prevent negative availability and shipment of expired stock. |
| 10 | Warehouses | Branch locations, bins, stock by location, transfer requests, dispatch, receipt, reconciliation | Record in-transit goods once. Investigate short receipts before closing transfers. |
| 11 | Suppliers | Contacts, lead times, payment terms, purchase history, price history and balances | Inactive suppliers remain visible on previous documents and cannot receive new orders. |
| 12 | Purchasing | Request quotes, compare offers, approve purchase orders, receive goods, inspect quantities, match bills, return goods | Match ordered, accepted and billed quantities. Route discrepancies to review. |
| 13 | Customers | Contacts, shipping and billing addresses, credit terms, credit limit, history and statements | Copy addresses onto issued documents. Require approval to exceed a configured credit limit. |
| 14 | CRM | Leads, sources, owners, stages, opportunities, follow-ups, notes, won/lost reasons | Convert a won lead to an existing or new customer once. Keep its history. |
| 15 | Sales | Quotes, expiry, order conversion, pricing, discounts, confirmation, reservations, backorders, returns | Confirm within availability by default. Explicit backorders remain unreserved. |
| 16 | Billing | Customer invoices, supplier bills, tax components, delivery-based billing, PDFs, credit and debit notes | Bill delivered lines once. Posted documents retain numbers and amounts after reversal. |
| 17 | Payments | Receipts, outgoing payments, references, allocations, partial settlement, refunds, reconciliation | Allocations never exceed the payment or open amount. Support advances later as unapplied credit. |
| 18 | Accounting | Account tree, journals, receivables, payables, fiscal periods, trial balance, profit and loss, balance sheet, cash flow | Balance every posted journal. Block locked periods and reverse errors through linked entries. |
| 19 | Expenses | Categories, receipts, recurring expenses, reimbursements, budgets, approvals and payout | Prevent self-approval where review is required. Never reimburse the same approved claim twice. |
| 20 | Projects | Project owner, client, team, milestones, due dates, budget, progress, time entries | Show overdue work and actual cost from approved time and linked expenses only. |
| 21 | Tasks | List and Kanban views, assignee, priority, comments, subtasks, due dates, dependencies | Prevent circular dependencies. Record changes in the activity history. |
| 22 | Delivery | Pick lists, packing, partial shipments, carrier reference, dispatch, delivery proof, failed delivery and return | Dispatch consumes stock once. Delivery confirmation never decrements it again. |
| 23 | Documents | Private folders, uploads, version history, previews, record attachments, download permissions | Parent permissions govern every download. Do not expose private files through public URLs. |
| 24 | Support | Customer tickets, categories, priority, assignment, internal notes, replies, deadlines, resolution and reopening | Customer-visible responses exclude internal notes and unauthorized attachments. |
| 25 | Notifications | In-app inbox, email templates, preferences, reminders, scheduled digests, failed-delivery retries | Notify after successful commit. A retry cannot create duplicate reminders for the same event. |
| 26 | Reporting | Filter by period, branch, warehouse, product or party. Save views, export CSV/XLSX/PDF and schedule reports | Totals reconcile with source records. Apply the same access controls to export and screen. |
| 27 | Dashboard | Role-specific KPIs, trends, pending approvals, alerts, shortcuts, recent activity | Every number opens the matching filtered list with the same date range and scope. |
| 28 | Audit | Actor, company, time, action, record, request ID, changed fields, reason, search and export | Append business mutations and approvals. Redact secrets and restricted personal data. |
| 29 | Settings | Currency, time zone, fiscal year, document series, units, tax rates, approval thresholds, invoice templates, email and integrations | Version applicable settings or snapshot them on documents. Historical totals remain stable. |
| 30 | AI assistant | Authorized business questions, source links, report summaries, draft emails, invoice extraction, anomaly flags, demand estimates and reorder suggestions | Disable cleanly without a provider. Require human review of drafts. Deny direct posting or arbitrary SQL. |

## 6. How records move through the system

### Purchasing and stock

1. Create a supplier and active product variant. A purchase order (PO) states quantity, agreed unit cost, warehouse and promised date. Approve or reject with a reason.
2. Receiving staff select a PO and enter quantities by line. Start with accepted quantities only. Later split physical receipt into accepted and held stock. Held stock is unavailable until inspection.
3. Each posted receipt writes a positive stock movement. Compute remaining quantity by order line, including open inspection quantities. A rejected delivery can be returned and replaced with a documented decision.
4. Finance matches the supplier bill against the order and accepted receipts. A price or quantity mismatch pauses approval. Allocate an outgoing payment and track the outstanding balance.
5. For a supplier return, reference the original receipt, validate remaining returnable quantity and current availability, move stock out and reconcile the supplier credit separately.

### Sales and delivery

1. Create a customer directly or convert a CRM lead. Approve a quote, copy its lines to a sales order (SO) and retain the quote link.
2. Confirm the order and reserve stock for each line together. If one line is short, roll back the entire confirmation in the initial release.
3. Pick quantities from the reservation. Dispatch reduces both on-hand and reserved quantities. Track partial fulfillment independently of billing. Release only the unshipped remainder on cancellation.
4. Generate invoices from dispatched quantities that have not been billed. Record a payment separately and allocate it to one or more invoices from the same customer.
5. For returns, check quantities against original dispatch minus previous returns. Record condition, warehouse disposition, credit decision and optional refund. A failed delivery goes through return receiving before stock becomes available.

### HR, expenses and projects

- Manager approves leave → attendance summary reflects paid/unpaid leave → payroll preview → finance approval → locked payslip → payout. Do not count a holiday as both unpaid absence and leave.
- Staff submit expense and evidence → manager approves → finance posts liability → reimbursement settles it. Project expenses reference the project once.
- Project → milestone → task → approved time entry → cost report. Use a rate snapshot for historical costs. Limit salary and cost visibility.

### State rules

| Document | Normal path | Exceptions |
|---|---|---|
| PO | Draft → approved → partly received → received → closed | Reject draft, cancel untouched order or close remainder with reason |
| SO | Draft → confirmed → partly dispatched → dispatched → closed | Release unshipped reservations on cancellation |
| Receipt / shipment | Draft → posted | Correct via linked return or reversal after validation |
| Invoice / bill | Draft → issued → partly paid → paid | Derive settlement from allocations and credits. Overdue is a date flag. |
| Payment | Draft → posted → allocated | Reverse allocation and payment with audit reason |
| Transfer | Draft → approved → in transit → received | Hold open for shortages. Cancel only before dispatch. |
| Approval | Pending → approved or rejected | Record reviewer, decision time and reason. Editing reviewed amounts invalidates approval. |

Keep fulfillment, settlement and approval separate. Use explicit actions such as `confirm`, `dispatch` and `reverse`. No general endpoint that overwrites financial status.

## 7. Data design

Start with ordinary Django foreign keys. Use generated primary keys and separate human-readable numbers. Scope business tables to a company. Include timestamps and actor references where useful. Prefer explicit foreign keys over a generic entity system.

| Area | Main records and relationships |
|---|---|
| Access | User ↔ Company through Membership(user, company, role, active). Company → Branch → Warehouse. Later add MembershipBranch for restricted locations. |
| Catalogue | Category → Product → Variant(sku, barcode, unit, active). Each product starts with one default variant. PriceList → PriceLine(variant, value, validity). |
| Partners | Company → Customer / Supplier → addresses and contacts. Lead → Opportunity → Quote → QuoteLine. |
| Procurement | Supplier → PurchaseOrder → PurchaseOrderLine. GoodsReceipt → ReceiptLine → PurchaseOrderLine. SupplierBill → BillLine referencing receipts. |
| Stock | StockBalance(warehouse, variant, on_hand, reserved). StockMovement(warehouse, variant, signed_qty, cost, source_line, event, time). Reservation(order_line, warehouse, remaining). Add Batch and per-batch balances in P6. |
| Sales | Customer → SalesOrder → SalesOrderLine. Shipment → ShipmentLine → SalesOrderLine. Invoice → InvoiceLine → ShipmentLine. ReturnLine references the original movement. |
| Money | Payment(direction, party, amount, method, reference) → PaymentAllocation → invoice or bill. CreditNote → original invoice. JournalEntry → JournalLine(account, debit, credit). |
| People | Department → Employee → Attendance, LeaveRequest, SalaryAssignment. PayrollRun → Payslip → PayslipLine. Employee → ExpenseClaim. |
| Work | Project → Milestone → Task → TimeEntry. Customer → Ticket → TicketMessage. FileVersion belongs to Document. |
| Shared | DocumentSequence, Approval, AuditEvent, Notification, IdempotencyRecord, CompanySettings, ExportJob. Add these as needed. |

### Database rules and calculations

- Unique membership per user/company, SKU per company, stock balance per warehouse/variant, document number per company/type/year and payment allocation per payment/target. Add a batch dimension with explicit handling of unbatched stock when introduced.
- Prices, quantities and costs use Decimal. Suggested storage: quantity 18,3; internal unit costs 20,6; posted INR amounts 18,2. Pass decimals as JSON strings. Reject fractional amounts for whole-unit SKUs. Round line totals consistently, then sum.
- For the first version, available = on hand − reserved. When holds are introduced subtract held quantities too. Enforce nonnegative counters and reserved + held ≤ on hand. Prevent direct editing of balances.
- Physical movements are append-only. A reservation affects availability only. Reconcile balances against signed movements and remaining reservations. Use a single service for all stock updates.
- Default cost method: moving weighted average per warehouse and SKU. New average = (old quantity × old average + accepted quantity × receipt cost) / new quantity. Dispatch stores the cost at that moment. Transfer at source cost. Restore sale returns at original issue cost. Handle zero stock explicitly.
- Net line = quantity × price − approved discount. Add applicable tax separately. Outstanding = issued total − applied credits − net allocated receipts. Track excess credit/refunds separately. Never disguise a negative balance by clamping it to zero.
- Receive and pay in one currency initially. Require exactly one payment target type on each allocation. Check company, party, currency, direction and open amount under lock.
- Use database constraints for simple invariants and transactional services for sums across rows. Protect posted references from deletion. Archive master records. Never recycle issued numbers.
- Index common filters such as (company, status, created_at), (company, customer, due_date) and (warehouse, variant, occurred_at). Add more based on query plans.

### Accounting boundary

P5 provides operational invoice and payment balances. P7 adds double-entry accounting. Before enabling financial statements, reconcile prior documents through a reviewed opening balance or a tested replay, never both. Use a fresh dataset for the simplest P7 demo.

| Event in the tax-free demo | Debit | Credit |
|---|---|---|
| Goods received ₹10,000 | Inventory | Goods received, not billed |
| Supplier bill ₹10,000 | Goods received, not billed | Accounts payable |
| Pay supplier ₹10,000 | Accounts payable | Bank |
| Dispatch goods costing ₹3,000 | Cost of goods sold | Inventory |
| Issue invoice ₹4,500 | Accounts receivable | Sales revenue |
| Receive ₹2,000 | Bank | Accounts receivable |

Each entry has equal total debits and credits, one unique source event and a posting date in an open period. Reverse with a linked opposite entry. Reports use posted journals only. Track dispatched but unbilled orders separately and review period-end treatment before using real accounts.

## 8. Architecture and code organization

Use a modular monolith. One Angular client calls one Django REST API backed by PostgreSQL. Domain modules share a database and explicit service functions. The core transaction must work with only Django and PostgreSQL running.

| Choice | Purpose and when to introduce it |
|---|---|
| Angular, TypeScript, Angular Material, Tailwind CSS | Forms, tables, dialogs and layout. Use one design theme. Prefer built-in state tools until complexity justifies a store. |
| Django, DRF, ORM, PostgreSQL | Auth, validation, migrations, transactions and reporting. Keep business operations in named Python functions. |
| Simple JWT, drf-spectacular | Short-lived access credentials and a generated OpenAPI schema with Swagger UI. |
| pytest, pytest-django, Postman, Playwright | Service and API tests, manual examples and browser journeys. |
| WeasyPrint or another verified PDF renderer | Render trusted invoice templates. Verify Windows prerequisites before committing to it. |
| Redis and Celery | Add for email, imports, scheduled reminders and exports. Cache only repeatable reads with explicit invalidation. |
| Django Channels | Optional if polling cannot meet live update requirements. |
| LangChain, LangGraph, pgvector | Optional after P9. Use adapters for models and retrieval. Only use graph orchestration for genuine multi-step flows. |
| Docker Compose and GitHub Actions | Add reproducible environments and continuous integration after local setup works. |

### Proposed repository layout

```text
swastik-erp/
  PROJECT_CONTEXT.md
  README.md
  .gitignore
  .env.example
  docs/
    PROGRESS.md
    decisions/
    diagrams/
    api/
  backend/
    manage.py
    pyproject.toml
    uv.lock
    config/                  # settings, urls, ASGI and worker configuration
    apps/
      accounts/              # users, authentication and roles
      organizations/         # company, membership, branch and preferences
      catalog/
      partners/              # customers and suppliers
      inventory/
      purchasing/
      sales/                 # CRM, orders and fulfillment
      finance/               # billing, payments, journals and expenses
      people/                # employee, attendance, leave and payroll
      work/                  # projects, tasks and support
      reporting/
      assistant/
      common/                # genuinely shared helpers and audit infrastructure
    tests/integration/
  frontend/
    src/app/
      core/                  # authentication, routing, HTTP and layout
      shared/                # reusable table, form, money and status controls
      features/              # lazy routes by business area
    src/styles/
  e2e/
  .github/workflows/
```

Create folders only when used. A Django app can start with models.py, serializers.py, views.py, urls.py, services.py and tests/. Add a selectors.py for complex reads when useful. Keep views thin, serializers responsible for input shape, services responsible for business decisions and models responsible for persistent constraints. Avoid hidden stock or financial changes in signals.

## 9. API contract

- Prefix: `/api/v1/`. Company-owned routes use `/api/v1/companies/{company_id}/`. Resolve active membership and allowed branches on every request.
- Use GET to read, POST to create or execute a named action, PATCH for drafts and editable master fields. Delete only eligible drafts. Use archive, cancel or reverse for historical data.
- Lists support `page`, `page_size` (default 25, maximum 100), `search`, allowed `ordering` fields and relevant filters. Return count, next, previous and results. Add deterministic tie-breaking by ID.
- Return ISO 8601 timestamps, decimal strings and stable machine-readable error codes. Use 201 for creation, 200 for successful actions, 400 for invalid input, 401 for missing/expired JWT, 403 for denied actions, 404 for inaccessible records, 409 for state conflicts.
- Document schemas, roles, errors and examples in OpenAPI. Publish a sanitized Postman collection. Never include working credentials.

| Relative routes under the company prefix | Operations |
|---|---|
| `products/`, `variants/`, `suppliers/`, `customers/`, `warehouses/` | List, create, detail, edit, archive |
| `purchase-orders/`, `purchase-orders/{id}/approve/`, `receipts/`, `receipts/{id}/post/` | Order and receive |
| `inventory/balances/`, `inventory/movements/`, `transfers/` | Availability, history and transfers |
| `sales-orders/`, `sales-orders/{id}/confirm/`, `sales-orders/{id}/cancel/` | Create, reserve and release |
| `shipments/`, `shipments/{id}/dispatch/`, `returns/` | Fulfillment and returns |
| `invoices/`, `invoices/{id}/issue/`, `supplier-bills/`, `payments/`, `payments/{id}/post/` | Billing and settlement |
| `reports/stock/`, `reports/receivables/`, `audit-events/` | Authorized reads and exports |

Global auth routes: `/api/v1/auth/login/`, `refresh/`, `logout/`, `me/` and password reset under the same auth prefix.

### Example: confirm an existing order

```http
POST /api/v1/companies/1/sales-orders/42/confirm/
Authorization: Bearer <access-token>
Idempotency-Key: demo-confirm-42-v1
Content-Type: application/json

{}
```

```json
{"id":42,"status":"confirmed","lines":[{"variant_id":7,"reserved":"30.000","warehouse_id":1}]}
```

If only 22 units are available, return HTTP 409 and leave the order unchanged.

```json
{"code":"insufficient_stock","detail":"Only 22 units are available.","fields":{"variant_id":7,"requested":"30.000","available":"22.000"}}
```

### Transaction recipe for a critical action

1. Authenticate, validate membership and action permission, then validate input. Never trust totals, actor or ownership supplied by the client.
2. Start `transaction.atomic()`. Claim a unique idempotency key scoped to company, caller and action. Include resource and payload in a request fingerprint. For an identical completed request return the saved result. Reject a reused key with a different fingerprint.
3. Lock the scoped document and affected balances with `select_for_update()` in a consistent order. For missing balance rows, create under a unique constraint and re-read under lock. Aggregate duplicate SKU lines before checking availability.
4. Recheck state and quantities. Write the document, ledger rows, counters, audit event and saved response together. Use unique source-event constraints as a second defense against duplicate posting.
5. Roll back on any error. Schedule noncritical notifications via `transaction.on_commit()`. For guaranteed retry later, persist pending notification jobs in the transaction and retry independently.
6. Test with separate PostgreSQL connections and real commits. Never use a cached availability value to approve a sale.

## 10. Access and data protection

| Role | Typical access | Limits |
|---|---|---|
| Owner | Company setup, role assignment, approvals, business reports | Company only. Sensitive HR access requires explicit permission. |
| Manager | Branch operations, reports and assigned approvals | No role escalation or unauthorized branches |
| Buyer | Suppliers, purchase drafts, supplier quotes | No stock adjustments or payments by default |
| Warehouse operator | Receipts, picks, stock counts, moves, dispatch | Cannot edit pricing, invoices or payroll |
| Salesperson | Leads, customers, quotes, sales and availability | No purchase cost, journals or payroll by default |
| Accountant | Bills, invoices, allocations, journals, financial reports | No physical stock adjustments |
| HR | Employee records, leave and payroll preparation | No unrelated financial approvals |
| Employee | Own attendance, leave, payslips, tasks and claims | No other employee's private records |
| Auditor | Approved read-only reports and history | Exports require separate permission |

- Start with owner, warehouse operator, salesperson and accountant. Add roles when their screens exist. Define action names such as `inventory.post_receipt` and `finance.reverse_payment`. Deny by default.
- Filter list queries before pagination. Apply the same scope to detail views, nested foreign keys, search results, background jobs, exports, cache keys, file downloads and AI tools. Test cross-company and cross-branch access explicitly.
- Use Django password hashing and validators. Prefer same-origin deployment. Keep access tokens in memory and rotating refresh tokens in HttpOnly cookies with Secure in production and an appropriate SameSite policy. Enforce CSRF validation for cookie-authenticated writes, including refresh and logout, and protect browser login. Revoke refresh credentials at logout. Clear client data on logout or company change.
- Keep secrets in environment variables. Rate-limit authentication and costly actions. Validate uploaded size, type and permissions. Store private uploads outside the public web root. Neutralize spreadsheet formulas when exporting untrusted text.
- Never log passwords, tokens, payment credentials or full private documents. Keep audit events separate from technical errors. Return a request identifier for support.

## 11. Frontend and reporting

**Navigation:** Overview, Sales, Purchasing, Inventory, Finance, People, Work, Reports, Settings. Hide unavailable modules and unauthorized actions. Keep company and branch visible in the header. On phones use a drawer, compact lists and full-width forms.

**First screens:** sign-in → company home → product and partner lists → purchase order → receive goods → stock ledger → sales order → dispatch → invoice → record payment. Give every page a clear next action. Use document links to move forward and backward through the chain.

- Reuse a filterable data table, line-item editor, searchable selector, money display, status badge, confirmation dialog and activity timeline. Keep filters in the URL.
- Show keyboard focus, readable contrast, field labels, useful empty states, retryable errors and unsaved-change warnings. Do not communicate status by color alone. Add dark mode after core screens are stable.
- Display server-calculated totals after saving. Show reserved, held, on-hand and available values separately. On a conflict refresh the affected rows and preserve unsaved input.
- Print invoices with document number, dates, parties, lines, totals, amount paid and balance. Keep an issued snapshot so later changes to company details do not change historical documents.
- Bulk import: download template → upload → preview parsed rows → validate company, references, duplicates and values → show row errors → confirm → produce result report. Start with all-or-nothing small imports.

| Report | Source and interpretation |
|---|---|
| Stock on hand / movement | Balances by warehouse and SKU, reconciled to movements. Opening + in − out = closing. |
| Sales and margin | Issued net invoice lines less credits, matched to related issue costs. Show tax separately. |
| Receivables and payables | Open amount by due date, current, 1–30, 31–60, 61–90 and over 90 days overdue |
| Purchases | Ordered, received, billed and outstanding quantities by supplier and period |
| Cash activity | Posted incoming and outgoing money by payment date, excluding reversed entries |
| People and work | Attendance exceptions, leave, payroll totals, overdue tasks and project spend, each permission scoped |

## 12. Optional AI and integrations

Start with deterministic report functions returning structured records. An optional assistant can choose a permitted function and summarize the result. Keep tools read-only. Let the user open the evidence and see the company, filters, dates and units used.

- **First question:** “Who still owes us money?” Call the receivables report. Return authorized parties, outstanding invoices and totals calculated by the backend. If no matching records exist, state that. Distinguish unavailable data from a genuine zero.
- **Invoice extraction:** uploaded document → extracted draft → highlight missing fields and duplicate supplier references → human review → normal billing API. No automatic posting.
- **Forecasting:** begin with a moving average and compare it with a simple last-period baseline using held-out dates. Show error and history length. Suppress unreliable forecasts. Reorder suggestions consider available stock, outstanding supply, demand and supplier lead time.
- **Email and anomaly review:** draft reminders only. Flag unusual amounts for inspection with the rule or evidence that triggered the flag.
- Do not send sensitive records to an external model by default. Keep providers replaceable. Treat uploaded text as data, never as commands. Never allow arbitrary SQL, unrestricted model access or permission changes through chat.
- Integrate SMTP, storage, shipping or payment providers one at a time through small adapters. Use local fakes first. Verify webhook authenticity, deduplicate event IDs and handle retries before enabling external writes.

## 13. Quality, operations and handoff

### Test checklist

- [ ] Two companies with the same SKU can coexist. Changing the URL, JSON foreign key or export filter cannot reveal the other company's records.
- [ ] A salesperson cannot post a supplier payment. Deactivated users lose access. Private files cannot be fetched by guessing IDs.
- [ ] The section 4 workflow matches every expected quantity, balance and gross profit.
- [ ] Two orders compete for the final unit. Exactly one succeeds. Duplicate confirmation, receipt, dispatch and payment requests have one effect each.
- [ ] An exception after the first line of a multi-line receipt rolls back all lines, movements, balances and pending notifications.
- [ ] Returns, partial delivery, cancellations, quarantine and transfers conserve quantities. A transfer neither creates nor destroys inventory.
- [ ] A paid invoice cannot receive an extra allocation. Reversing payment restores the balance. Closed-period journals cannot change.
- [ ] Employee and finance reports respect field-level permissions. Leave and reimbursement approvals cannot be duplicated.
- [ ] A browser test completes sign-in through settlement. A keyboard user can complete the main forms. Mobile layouts remain usable.
- [ ] AI respects role scope, declines unsupported answers and fails gracefully when disabled.

### Development and release practices

- Use clear domain names, small functions, Python type hints and typed Angular API responses. Prefer direct ORM queries and tested service functions. Avoid generic repositories, a custom framework, microservices and event sourcing until a measured need arises.
- Use migrations for schema changes. Include a data migration when existing rows must be populated. Review destructive migrations and back up first. Never reset a shared database to make tests pass.
- Document setup in README using commands verified on Windows. Include an environment template with placeholders for database URL, Django secret, allowed hosts, debug mode, email and optional worker settings. Keep populated files out of Git.
- Run tests against PostgreSQL, check migrations, validate OpenAPI, lint and build Angular in CI. Use synthetic fixtures. Keep an API collection, entity diagram and example user flows under docs/.
- Profile slow endpoints before caching. Use related-object loading, pagination, database aggregation and measured indexes. Record dataset size, query counts and timings. Never claim performance improvements without measurements.
- For deployment, separate development and production settings, disable debug, configure HTTPS, restrict hosts and origins, apply migrations, collect static assets and run smoke tests. Monitor server errors, slow requests and failed jobs.
- Back up the database and private files, restrict access and rehearse restoring both to a separate environment. Verify row counts, file links, outstanding balances and ledger totals. Document the rollback plan.
- For a public demo, use only synthetic records, limit write access, disable real email/payment actions and provide a reset procedure. List only working features in the portfolio.

### Rules for Codex and Claude Code

1. Read this brief, repository instructions, README and docs/PROGRESS.md. Inspect current implementation before editing. Treat repository code and passing tests as evidence of existing functionality.
2. Work on the requested milestone. If no milestone is specified, start with the first incomplete one. Keep unrelated modules untouched. Do not let two tools edit the same migration or feature concurrently.
3. Explain the business rule in ordinary language. Name the entities that change and the failure cases. Prefer a small complete change over speculative abstractions.
4. Include permission checks, migration, validation, negative tests, positive tests, API example and UI states where applicable. Avoid new services or dependencies without documenting the benefit.
5. Run relevant checks and report exact results. Distinguish skipped, failed and passing checks. Never invent outputs, credentials, business rules or completed features.
6. Record changes in docs/PROGRESS.md. Keep this file as the product specification. If implementation differs, describe the decision and update the affected section intentionally.
7. At the end, provide a short walkthrough: what changed, how to run it, how to test it manually, what can fail, what remains and how to explain the design. Do not push, publish, spend money or delete existing data without authorization.

### Progress entry template

```markdown
## P1.1 — Foundation
Status: planned
Business outcome:
Files and migrations:
Commands run and actual results:
Manual demonstration:
Decisions and trade-offs:
Known limits:
Next task:
```

### Technical references

Use the documentation matching the installed versions. These references explain the patterns used above.

- [Django transactions and commit callbacks](https://docs.djangoproject.com/en/5.2/topics/db/transactions/)
- [Django row locking and transaction tests](https://docs.djangoproject.com/en/5.2/ref/models/querysets/#select-for-update)
- [Django CSRF protection](https://docs.djangoproject.com/en/5.2/howto/csrf/)
- [DRF permissions and list filtering](https://www.django-rest-framework.org/api-guide/permissions/)
- [ERPNext stock reservation](https://docs.frappe.io/erpnext/stock-reservation), [batch tracking](https://docs.frappe.io/erpnext/batch) and [quality inspection](https://docs.frappe.io/erpnext/quality-inspection) for workflow examples
