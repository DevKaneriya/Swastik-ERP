# Swastik ERP — Through P11 · local release

Angular, Django REST Framework and PostgreSQL for local trading operations. A user is a login, not a company. Each membership links
one user to one company and carries that user's role and active flag. PostgreSQL
rejects duplicate user/company pairs. Each branch belongs to one company, so both
demo companies can have a Main branch. Company codes are stable seed identifiers;
display names need not be unique.

## Windows PowerShell

Verified with uv 0.12.22, Python 3.14.8, PostgreSQL 17.11, Django 5.2.20,
DRF 3.18.3, psycopg 3.3.10, django-environ 0.14.0, pytest 9.2.0,
pytest-django 4.14.0 and Ruff 0.17.8. uv installs the locked Python packages.
django-environ parses the root environment file and database URL; psycopg's
binary distribution avoids a Windows compiler requirement.

### Fresh checkout only

Install uv and PostgreSQL with its command-line tools. From the repository root:

```powershell
$env:Path = "C:\Program Files\PostgreSQL\17\bin;$env:Path"
uv --version
psql --version
powershell -NoProfile -ExecutionPolicy Bypass -File .\setup-local.ps1
Set-Location backend
uv sync --locked
uv run python manage.py migrate
uv run python manage.py seed_demo
uv run python manage.py seed_demo
```

The script creates a loopback-only cluster on port 55432, not the system service.
It generates random credentials in the ignored .env and .local/admin-password.
Keep both private. The application role has CREATEDB for pytest's separate
test_swastik_erp database, not superuser access. The script refuses to overwrite
existing files. If startup fails, inspect .local/postgres.log and check the port.
Alternatively copy .env.example to .env and supply your own dedicated local
PostgreSQL URL, secret and strong demo passwords. Process variables take precedence.

### Return to this workspace

The local database is already initialized here. From the repository root:

```powershell
pg_ctl -D .local/data status
if ($LASTEXITCODE -eq 3) { pg_ctl -D .local/data -l .local/postgres.log -o "-h 127.0.0.1 -p 55432" -w start }
Set-Location backend
uv sync --locked
uv run python manage.py migrate
uv run python manage.py check
uv run python manage.py makemigrations --check --dry-run
uv run pytest -q
uv run ruff check .
uv run ruff format --check .
uv run python manage.py runserver 127.0.0.1:8000
```

Stop Django with Ctrl+C. To stop only this cluster from the repository root:
`pg_ctl -D .local/data -m fast -w stop`.


### Start the Angular client

In another PowerShell window from the repository root (Node 22.20.0, npm 11.6.1):

```powershell
Set-Location frontend
npm.cmd ci
npm.cmd start
```

Open http://127.0.0.1:4200/ and keep both servers running. Use the same host
throughout. The development proxy forwards /api/ to Django on port 8000. Stop
either server with Ctrl+C. Use only synthetic records; this is a development setup.

## Additional workflows

See the [operator guide](docs/USER_GUIDE.md#administration-and-daily-work)
for invitations, private account recovery, branch grants, CSV import,
approvals, delivery exceptions, task boards and financial statements. The
[progress log](docs/PROGRESS.md) separates tested release functionality from
later catalogue options.

## Manual demonstration

1. Sign in as traders_owner with DEMO_TRADERS_PASSWORD from the ignored root
   .env and choose Demo Traders. In a different browser profile, supply_owner
   with DEMO_SUPPLY_PASSWORD sees only Demo Supply. Owners are not Django admins.
2. From an empty company, create Unit **Each**, then Product **Bottle**, SKU
   **BOTTLE-750**, unit Each. A product creates its first variant in the same
   transaction. Add a warehouse Main under branch Main, a supplier and a customer.
   Search for the SKU in Products or Variants. The same SKU can exist in the
   other company but not twice in this company, including archived rows.
3. Create a purchase order for 100 units at INR 100. Approve it. Receive 60.
   Try 41: the server rejects it without changing stock. Receive 40 instead.
4. Create a sales order for 30 at INR 150. Confirm it: 100 on hand, 30 reserved,
   70 available. Dispatch 20: 80 on hand, 10 reserved, 70 available. Dispatch
   the last 10: 70 on hand, none reserved. Alternatively cancel the remaining
   10 after the first dispatch: 80 remain available, no dispatch is reversed.
5. Confirm delivery in Shipments. It does not deduct stock again. Open Stock
   movements and follow a source number to its receipt or shipment and then the
   order. Search and page through company-scoped lists.
6. Under Supplier bills, record the purchase order with a due date. Under
   Invoices, issue the sales order. Each action includes only unbilled receipt
   or dispatch lines. Check the invoice PDF and the INR 10,000 payable.
7. Under Payments choose Customer receipt. Enter a reference, INR 2,000 and
   allocate 2,000 to the INR 4,500 invoice. Overview should show 2,500
   receivable, 7,000 inventory cost and 1,500 gross profit. Follow the invoice
   link in Payments, then Batches and the receipt number. Record the remaining
   2,500 and check Paid. Use Supplier payment to settle the bill separately.
8. To inspect a return, use Dispatch trace to choose a pick. Return two and
   quarantine one. Available becomes 71, on hand 72. In Credit notes select
   that return. The customer now has INR 300 credit due, not a cash refund.
   For transfers add a second warehouse, request, approve, send and enter the
   actual count on receipt. A mismatch keeps the goods in transit.
9. Convert a lead, issue a quote, approve and convert once. Review a different
   user's expense before reimbursement. Journal entries show the source and
   equal debit/credit amount. Reverse payments before reversing an invoice.
   Lock period blocks posting through the selected date; use only on test data.
10. For People, assign HR to a separate member and link an employee by username.
    HR reviews leave and prepares payroll. Only an owner or accountant with
    explicit HR access can finalize or pay another person's salary. The demo
    prorates monthly pay by calendar days less approved unpaid leave. Paid
    leave is included, not added again. Preparation freezes the month's inputs.
11. Create a project with member usernames, assign a task and approve another
    member's time. Export managed project costs from Projects. Upload a small
    file to one project or ticket and check that an unrelated user cannot
    fetch it. Switch company returns to the membership chooser without keeping
    the previous screen or search. Only users with multiple memberships can
    open another company.

An optional system administrator can be created from backend with
`uv run python manage.py createsuperuser`. Manage memberships at
http://127.0.0.1:8000/admin/ in a separate profile. This is a trusted global
console; Django superuser status alone grants no company API access.

## Tests and API

Run from the repository root after installing both lockfiles. The browser test
uses installed Microsoft Edge, the built Angular files and a Django live server
on pytest's separate database. It creates its own temporary credentials and
does not post orders to the development database.

```powershell
Set-Location frontend
npm.cmd run build
npx.cmd tsc -p tsconfig.spec.json
npx.cmd prettier --check src e2e
Set-Location ../backend
uv lock --check
uv run python manage.py check
uv run python manage.py makemigrations --check --dry-run
uv run python manage.py migrate --check
uv run python manage.py spectacular --validate --fail-on-warn --file "$env:TEMP\swastik-schema.yaml"
uv run ruff check .
uv run ruff format --check .
uv run pytest -q tests e2e
```

See the [API walkthrough](docs/api/README.md), [progress](docs/PROGRESS.md)
and [original brief](PROJECT_CONTEXT.md). See the [operator guide](docs/USER_GUIDE.md) for
reports, saved views, supplier invoice review and forecasting. See the
[release runbook](docs/RELEASE.md) for deployment, profiling, backup,
restore verification and rollback. A local release is not a public deployment.

For a quick check, choose **Reports → Receivables** after the first payment.
The INR 2,500 outstanding balance links to its source invoice. Switch to Cash,
Sales or Trial to reconcile payments, margin or journal activity. To enable
the optional offline question router, set ASSISTANT_ENABLED=True in the local
environment and restart Django. It recognizes a small allowlist of questions;
it does not send messages, write transactions or contact a model provider.
Run the local jobs described in the [runbook](docs/RELEASE.md#local-jobs-and-handoffs) for recurring expenses and reminders. Daily/weekly saved report checks run when the operator invokes
`uv run python manage.py run_reports`. The database-backed inbox receives
a private notification, never an emailed attachment.

This is a single-currency development example. The reference trade uses zero tax and no discount. See [advanced workflows](docs/USER_GUIDE.md#advanced-workflows) for optional policies, settlement and trade controls. ReportLab generates
PDFs locally without a browser or external service; pypdf extracts text for review
and verifies PDFs in tests. openpyxl writes spreadsheet exports. Waitress and
WhiteNoise serve the application and built assets behind a TLS proxy. This is not statutory invoicing, payroll or a bank integration.
Review opening stock before relying on migrated data: pre-batch balances are
labelled estimates, not proof of historical picks. Back up before making any migraitions;
the historical movement replay is forward-only.
