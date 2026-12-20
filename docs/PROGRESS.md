## P1.1 - Foundation
Status: complete, 2026-12-20. Local only.

Business outcome: Each owner can discover only companies with an active membership.
A disabled link stops granting access on the next request, even within a session.

Files and migrations:
- Root README, setup-local.ps1, .env.example and .gitignore; backend uv project and lock.
- backend/config: settings, routes, DRF error codes and server entry points.
- backend/apps/accounts: custom AbstractUser and admin, 0001_initial before admin migrations.
- backend/apps/organizations: Company, Branch, Membership, 0001_initial,
  admin, list serializer/view and transactional seed_demo.
- backend/tests/integration/test_foundation.py: PostgreSQL integration coverage.

Commands run and actual results (PowerShell; see [README](../README.md) for setup):
- setup-local.ps1 initialized PostgreSQL 17.11 on loopback port 55432.
  Default service required credentials and was left untouched.
- uv sync --locked and uv lock --check passed. A redundant startproject invocation
  refused to overwrite the existing scaffold; the original files were retained.
- uv run python manage.py makemigrations accounts organizations created both migrations.
  migrate applied all migrations; repeat reported none pending. check: no issues.
  makemigrations --check --dry-run: no changes.
- uv run python manage.py seed_demo twice: two companies, two Main branches,
  two users, two active owner links confirmed by ORM counts and owner lookup.
- uv run pytest -q: 12 passed in 18.85s, none skipped. Includes session login and
  CSRF, both owners, inactive links/users, search, duplicate membership,
  rollback, seed safeguards, admin pages and no implicit admin API access.
- Initial Ruff mutable class defaults corrected with tuples in handwritten code;
  generated migration lists exempted from RUF012. uv run ruff check . passed;
  uv run ruff format --check . confirmed 24 files formatted.
- Loopback HTTP smoke via temporary WSGI server: health 200, anonymous list 403.
  Authenticated flows tested with Django test client, not manually in a browser.

Manual demonstration: [PowerShell and two-session walkthrough](../README.md#manual-demonstration).

Decisions and trade-offs: One database, two Django apps. Membership stores the role
because a login can have different responsibilities at each company. Both filters
share one join before search and pagination. No separate service layer for a single read.
The seed runs atomically and never reactivates access or replaces passwords.

Known limits: development only; admin is global and reserved for trusted operators.
No JWT, company context, action authorization, frontend or operational modules.

Next task: P1.2 login, refresh, logout, company context and role checks. Not started.

## P1.2 through P4 - completed 2026-12-20
Scope confirmed: JWT and access, Angular and schema, master data, purchasing and sales through dispatch. P5 onward stays pending.

Applied additive PostgreSQL migrations for token revocation, company master data, orders and stock. Angular 21 scaffold and scoped API in development.

JWT, scoped master data and stock actions implemented. Initial workflow test exposed a DRF dispatch method collision; corrected while keeping the dispatch URL. Six targeted API tests passed. Angular production build and isolated Edge journey passed after switching the select locator to its accessible role. The phone layout was then changed to show availability without horizontal scrolling.

### P1.2 - Authentication and authorization
Complete. accounts/views.py, common/views.py, config and the Simple JWT blacklist
migrations add JWT login, me, rotating refresh and logout. CSRF protects login and
cookie writes. Access stays in memory, refresh is HttpOnly. A membership is
resolved on every company request. Anonymous API requests now receive 401.
An existing access token expires normally after logout, not instantly.

### P1.3 - Angular and API schema
Complete. frontend/src/app provides sign-in, company selection, a lazy workspace,
role-aware navigation, search, pagination and shared editors. Angular Material,
Tailwind and local IBM Plex fonts are installed. drf-spectacular serves OpenAPI
and Swagger. [API guide and collection](api/README.md).

### P2 - Master data
Complete. catalog, partners, inventory and common models, serializers, views and
initial migrations. Products start with a variant. Archived data stays available
to historical documents. Company-scoped foreign keys, uniqueness and locked
financial-year counters protect master data and order numbers.

### P3 - Purchasing
Complete. purchasing and inventory services, views and migrations. Approve or
reject drafts, receive partially, cancel untouched purchases or close remainders.
Receipts write signed movements and update weighted costs. Inventory migrations
0001 through 0003 separate the foreign keys to purchasing and sales.

### P4 - Sales
Complete. sales models, services, API and initial migration. Confirmation locks
balances in variant order and reserves all lines or rolls back. Dispatch consumes
reserved and physical stock once. Cancellation releases only the remainder.
Delivery confirmation leaves stock unchanged. [Relationships](relationships.md).

### Evidence and handoff
- Windows: uv lock --check, Django check, makemigrations --check --dry-run and
  migrate --check passed after applying migrations. spectacular --validate
  --fail-on-warn passed. Ruff check and format --check passed (63 Python files).
- npm.cmd run build, npx.cmd tsc -p tsconfig.spec.json and Prettier checks passed.
- uv run pytest -q tests e2e: 26 passed in 25.83s, no failures or skips.
  Includes competing PostgreSQL connections for the last unit, simultaneous
  duplicate receipt, role changes, cross-company references, rollback and retries.
- Edge used the production build with an isolated live test server. Received
  60 + 40, reserved 30, dispatched 20 + 10, confirmed delivery, followed stock
  movement links and verified 70 available at 1440, 900 and 390px.
- Actual Angular proxy smoke: both demo owners signed in separately; refresh
  after reload and logout succeeded. Local demo purchase and sales counts: 0.
- The Postman collection was JSON-checked but not run in Postman. Development
  servers only. Roles are company-wide, quantities whole, and example prices
  tax-free. No later-stage billing, accounting or branch access rules.
- [Setup, test commands and manual demo](../README.md). Next: P5 billing,
  supplier bills, payments, allocations, PDF and operational dashboard. Not started.

## P5-P9 - milestone acceptance checks passed (local development)
Status: complete for the five milestone gates, 2026-12-20. P10 and P11 remain pending.

P5/P6 schema and services applied on a database with zero historical movements. Added legacy opening-lot and journal migrations, traceable picks, receipts, transfers, return credits and invoice/payment actions. Existing 13 workflow tests passed. Rendered and inspected the two-line invoice PDF.

### Outcomes and business decisions

- P5: Issue once per unbilled dispatch or receipt line. Preserve issuer, party,
  address, SKU and prices. Payment allocation locks the targets in ID order;
  the total must match and every target must be open for the same party and
  direction. Replaying a request key does not create another payment.
  Reference: 70 available, INR 7,000 stock value, 4,500 revenue, 3,000 cost
  of sales and 1,500 gross profit. INR 2,000 received leaves 2,500. The last
  2,500 settles the invoice; a separate 10,000 pays the supplier.
- P6: Earliest-expiring usable lots are picked first. A return references the
  pick and restores original issue cost. Two returned, one quarantined gives
  72 on hand and 71 available. Finance can issue a separate INR 300 credit.
  Transfers retain origin and source cost. A count mismatch leaves the goods
  in transit. Stock counts reject stale quantities. Barcode search is scoped.
- P7: Lead and approved quote conversion are one-time actions. Expense review
  cannot be self-approved. Each source posts an equal debit and credit;
  reversals link to the original rather than editing it. A locked period
  rejects posting in the same transaction. Aging uses remaining balances.
- P8: HR or explicit access is required for personnel administration. Payroll
  preparation freezes attendance and leave. Two unpaid days in a 30-day month
  reduce INR 30,000 to 28,000 once. A colleague cannot read the slip.
- P9: Approved time and expenses determine project cost. Projects and tickets
  restrict their own attachments. Notifications are recipient-only. CSV export
  is limited to managed projects. Switch company destroys the current workspace
  and reloads active memberships, including when one user owns both companies.

### Files, verification and limits

- Django: catalog 0002, organizations 0002, inventory 0004–0006, finance
  0001–0004, people and work 0001. See [relationships](relationships.md).
  Angular: company chooser, register screens, receipt editor, document links
  and authenticated downloads. ReportLab generates PDFs; pypdf checks content.
- [Commands and manual walkthrough](../README.md), [API examples](api/README.md).
  Migrations applied. uv lock --check, Django check, migration drift and pending
  checks, OpenAPI validation with --fail-on-warn, Ruff check and format (98 files),
  Angular production build, TypeScript, Prettier and git diff --check passed.
- uv run pytest -q tests e2e: 33 passed in 80.24s, no failures or skips.
  Edge exercised sign-in, receipt, dispatch, PDF download, payment trace,
  partial and full settlement, responsive balances and company switching.
  After adding a historical replay regression, uv run pytest -q
  tests/integration/test_release.py: 8 passed in 23.58s (seven overlap the
  preceding run). The replay test uses isolated synthetic movement data.
  The Angular development proxy returned HTTP 200 for API health.
- Limits: INR, whole units, tax-free examples, calendar-day payroll, no statutory
  filing or live banking. Credit due is not an automatic cash refund. Transfers
  require full receipt after investigation. Opening batches are estimates, not
  invented historical picks. Private database files are limited to 1 MiB.
  No public deployment, AI or changes to earlier pending work.
- Next at this checkpoint: P10.

## P10 and P11 — local milestone gates passed
Status: verified locally, 2026-12-20. The original brief remains the product
specification. These are the section 3 gates, not a claim that every advanced
option in the section 5 catalogue has shipped.
Initial clean install passed 38 tests including the browser and a populated
restore (61 tables, 401 rows). Added private saved views and scheduled checks;
then repeated verification with the new supplier-document review workflow.

### P10 — Intelligence and reporting

- [Reporting](../backend/apps/reporting/) and [Angular reports](../frontend/src/app/workspace/reports.ts):
  receivables, payables, sales margin, purchase quantities, cash flags, trial
  activity, stock movement, forecasts, attendance, payroll and project costs.
  Export and questions share scoped report functions. CSV/XLSX neutralize
  formula-like text. Saved views belong to one membership; run_reports checks
  permissions on each run and notifies once per due interval.
- Finance 0005 adds a supplier/reference uniqueness constraint for active bills.
  Reporting 0001 persists saved filters, never report rows. The parser reads
  selectable PDF or UTF-8 text into a review form, not a posted bill. The
  normal billing operation checks the reviewed amount against receipt lines.
- The optional offline assistant is disabled by default. It routes approved
  questions to live source links; unsupported requests cannot execute queries,
  send reminders or create transactions. No LLM, paid provider or OCR is used.
  The forecast compares held-out dispatch errors and suppresses weak results.
- [Operator examples](USER_GUIDE.md) and [API requests](api/README.md).

### P11 — Release and recovery

- [Production settings](../backend/config/production.py), loopback Waitress,
  WhiteNoise, TLS proxy template, request IDs, slow/error logging, PowerShell
  verifier, CI configuration and [deployment/rollback guide](RELEASE.md).
  The workflow YAML and PowerShell parsed locally. Hosted CI was not run.
- Installed both lockfiles into a separate clean directory, built Angular
  and ran the first 38-test suite against a fresh PostgreSQL test schema.
  Final workspace run: uv run pytest -q -s tests e2e --tb=short, **39 passed
  in 196.07s**, no failures or skips. Edge exercised filtered source navigation,
  saved views, human-reviewed supplier billing, settlement and company switch.
- Final uv lock, Ruff lint and format (118 files), Django checks and deployment
  checks, migration checks, OpenAPI --fail-on-warn, static collection, Angular
  production build, TypeScript, Prettier and git diff --check passed.
- [Recovery fixture](../backend/tests/integration/test_recovery.py): one SKU,
  two receipts, two dispatches, one invoice and bill, one partial payment and
  one private attachment. Single authenticated samples: receivables 7 queries /
  16.3 ms, stock 6 / 17.9 ms, dashboard 11 / 24.7 ms. Not a load benchmark.
  Restored all 62 tables, 407 rows matched by count and content, including
  links, document bytes, stock 70, outstanding INR 2,500 / 10,000 and journal
  data underlying gross profit INR 1,500. Local development backup separately
  verified 62 tables / 352 rows. Archives stay in ignored private local storage.
- Local release smoke on port 18081 (8080 unavailable): forwarded HTTPS scheme
  returned 200 for Angular root, current bundle, static CSS and health; anonymous
  companies 401, plain HTTP 301. Development proxy health 200. This did not test
  real certificates, enable OS scheduling, push code or publish the app.
- No remaining numbered local gates. Public cutover requires an approved host,
  secrets and TLS. Demo limits still apply: company-wide roles, whole units,
  tax-free INR, simplified payroll, small in-memory reports. Advanced catalogue
  options such as branch-specific grants, OCR, statutory rules and external
  integrations are not represented as complete.

## Catalogue follow-up — local release verified
Reviewing section 5 beyond the milestone gates. First pass: membership and
branch isolation, account lifecycle, mutation history, credit exposure and
unreserved backorders. Changes are local; test data stays isolated.
38 existing backend tests passed after the access changes, followed by four
targeted catalogue tests. Added refund posting, ticket replies/private notes
and attachment version history; all eight release tests passed.

Catalogue update: CSV review/import, product grouping and low-stock thresholds,
CRM follow-up and loss history, shipment failure/proof, staff exit, adjusted
payslips, and journal-derived statements. The combined PostgreSQL and browser
run passed 48 tests. Added operator-assisted password recovery, a restricted
client selector, project progress, task groups, priorities, comments and board.
A separate migration identifies pre-existing converted leads by customer link.
Final verification: `uv run pytest -q tests e2e --tb=short` passed all 50
tests in 274.63 seconds, including the browser workflow. Ruff lint and format
(134 files), Django production checks, migration drift and application checks,
OpenAPI validation, Angular production build, TypeScript, Prettier and diff
whitespace checks passed. Git reported only line-ending notices. Finance 0008
was applied separately; a post-migration query found zero converted leads
without won status. Local proxy smoke: root 200, health 200, anonymous company
list 401. No external messages, public deployment or push.

Migrations: organizations 0003, common 0002, partners 0002, finance 0006–0008,
catalog 0003, people 0002, sales 0002 and work 0002–0003. Follow the
[operator examples](USER_GUIDE.md#administration-and-daily-work) or
[API guide](api/README.md#catalogue-extensions). Verify the new grant by
switching a warehouse member to one branch, then checking balances and the
stock export. A foreign warehouse must not appear in either.

### Earlier backlog (superseded by the advanced catalogue entry below)

- Organization and people: richer company settings, calendars and staff
  history, punch corrections, breaks, holidays, half days and statutory payroll.
- Trade: image and barcode tooling, price lists, RFQ comparison, supplier
  returns, discounts and configurable tax components. No bank reconciliation
  feed, advances, custom account tree or recurring expense engine.
- Work: one subtask level, milestone labels rather than independent milestone
  records, and ticket/project attachments rather than a general folder browser.
- Reporting and integrations: dashboard drill-downs are not universal. Saved
  checks use the local job, not hosted scheduling. OCR, external email, banking,
  shipping providers and public hosting remain outside the verified local build.

At this checkpoint the next task was to extend the purchasing workflow with supplier returns and debit
notes, including conservation and closed-period tests, before expanding tax
or external provider support.

## Advanced catalogue implementation
Status: local implementation verified; no live integrations enabled.

Supplier return and calendar tests passed (2). Added bank matching, advances, manual journals, recurring claim generation, RFQ comparison, dated price lists, images, policy snapshots, milestones and file previews. Windows OCR read the synthetic PDF total locally. Broader verification in progress.

### Advanced catalogue — verified local handoff

- Purchasing, catalogue and stock: RFQs with price and lead-time comparison,
  one draft PO per selection, billed-lot returns and debit notes, protected
  reservations, average-cost variance, price lists, private product images
  and Code 128 labels. Pillow is now an explicit dependency.
- Finance: per-line discount and tax snapshots, cumulative rounding of
  partial credits, component reversals, customer advances and allocations,
  CSV or individual bank reconciliation, custom account hierarchy, manual
  balanced journals and reversals, category budgets and recurring claims.
  Monthly generation cannot approve or pay claims. Finance overview metrics
  now drill into the scoped contributors and source lists.
- People and administration: versioned issuer and rate settings, holiday
  exclusions, morning/afternoon leave, break deductions, HR corrections with
  original punches, payroll withholding snapshots and a separate liability.
- Work: dated project milestones, nested tasks, searchable folder labels,
  private file previews, reminder preferences and retry-safe daily summaries.
  Local adapters: draft EML with attached invoice, payment request JSON,
  shipment manifest JSON and bank CSV. Windows OCR read a synthetic PDF
  total and extracted RK-203, 2027-01-31 and INR 1500.00 from a PNG,
  correctly marking the missing PO for review.
- Migrations applied: catalog 0004, finance 0009–0011, inventory 0007,
  organizations 0004, people 0003–0005, purchasing 0002, work 0004–0005.
  Existing zero-rate invoices and whole-day leave retain their values.
- Final verification: `uv run pytest -q tests e2e --tb=short` passed 59
  tests in 142.64 seconds including Edge settlement and source drill-down.
  Earlier transient import, response-type, TypeScript and schema naming
  failures were resolved before the final run. Ruff lint and format (155
  files), lock check, Django checks including production, migration drift
  and application checks, OpenAPI validation with warnings treated as errors,
  Angular production build, TypeScript, Prettier and diff whitespace passed.
  Local restore rehearsal matched 77 tables and 451 rows. Proxy health and
  root returned 200; anonymous access to quote requests returned 401.
- [Manual guide](USER_GUIDE.md#advanced-workflows), [API examples](api/README.md#advanced-endpoints)
  and [operator jobs](RELEASE.md#local-jobs-and-handoffs). Use a separate
  synthetic company to test policy changes. No external communications,
  provider operations, production deployment, push or publication.
- Limits: INR, IST and one configurable tax component per invoice; the
  withholding formula is a configurable example, not jurisdiction-specific
  payroll or a tax filing engine. File handoffs are not live provider APIs.
  Folder labels inherit record permissions; there is no standalone file
  system. Jobs are runnable, not installed on an external scheduler. OCR
  depends on Windows language support. Development servers are local only.
- Next: obtain the applicable tax and payroll requirements, provider and
  deployment choices, then validate with synthetic provider sandboxes and
  independent compliance review before enabling any live use.

