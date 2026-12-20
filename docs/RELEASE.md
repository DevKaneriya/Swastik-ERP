# Release and recovery runbook

## Developer verification

Use the [Windows setup](../README.md) and locked dependencies. The development
cluster is private to this workspace; use synthetic records. PostgreSQL's
pg_dump and pg_restore must be on PATH, compatible with the server. Tests
create databases and require CREATEDB on the test role. They use a fresh
PostgreSQL schema and the built Angular client. Do not point them at a shared
test database. Run the following from the root with the development frontend
stopped if npm ci needs to replace its installed packages:

```powershell
.\deploy\verify.ps1
Set-Location backend
uv run pytest -s -q tests/integration/test_recovery.py
```

The second command profiles authenticated endpoints on the synthetic order
and compares the restored database to the exact exported snapshot. Timings
depend on this machine and load. The [CI workflow](../.github/workflows/verify.yml)
uses PostgreSQL 16 and Chromium; local Windows verification uses PostgreSQL 17
and Edge. CI must run on a hosting service before its result can be claimed.

## Build and serve

1. Use a separate host configuration. Supply a strong unique DJANGO_SECRET_KEY,
   DATABASE_URL, DJANGO_DEBUG=False, explicit DJANGO_ALLOWED_HOSTS and the
   HTTPS DJANGO_TRUSTED_ORIGINS. Never reuse demo credentials. Use a dedicated
   database role and separate backup operator. Keep ASSISTANT_ENABLED=False
   unless local fixed-question routing is wanted. No external provider or keys
   are used. Set ERP_HOST for the TLS proxy and optionally ERP_PORT in the
   service environment (default 18081).
2. Take and verify a backup before migrations. From the root:

```powershell
Set-Location frontend
npm.cmd ci
npm.cmd run build
Set-Location ../backend
uv sync --locked --no-dev
$env:DJANGO_SETTINGS_MODULE='config.production'
uv run --no-dev python manage.py check --deploy --fail-level WARNING
uv run --no-dev python manage.py migrate --noinput
uv run --no-dev python manage.py migrate --check
uv run --no-dev python manage.py collectstatic --noinput
uv run --no-dev python -m config.serve
```

3. Waitress binds loopback only. WhiteNoise serves the compiled Angular root
   and collected static assets. The built asset list is loaded at startup:
   restart the service after each build. Only the local proxy should be able
   to reach the application port. [Caddyfile](../deploy/Caddyfile) describes
   same-origin HTTPS termination. Validate the hostname, DNS, firewall,
   certificates and all subdomains before enabling HSTS on a real domain.
   Run Caddy with that configuration only on an approved deployment host.
   No public host, DNS, certificate or external delivery is configured here.
4. Smoke-test HTTPS: / and an Angular bundle return 200; /api/v1/health/
   returns ok; anonymous /api/v1/companies/ returns 401; HTTP redirects
   to HTTPS. Sign in, view the intended membership, download a permitted
   report, switch company and sign out. Health is liveness, not a database check.
5. Run `uv run --no-dev python manage.py run_reports` from backend under
   production settings once daily using the deployment's job runner. It locks
   each due view, rechecks current permissions and writes one inbox notification
   per interval. Repeating after success is safe. No OS schedule is installed
   by this repository. Monitor exit status, last successful run, 5xx counts,
   backup age, available disk space and warnings for requests taking at least
   one second. Logs use request IDs and route patterns, not submitted files.
   Keep debug off; restrict server logs to operators.

## Back up and restore

In a restricted, encrypted directory outside the public asset root, choose a
new archive path. For the local example, from backend:

```powershell
$archive = "../.local/swastik-$(Get-Date -Format yyyyMMdd-HHmmss).dump"
uv run python manage.py backup_erp $archive --verify
```

A custom PostgreSQL archive includes private attachment bytes and links, payroll,
password hashes and refresh records. It is **not encrypted by pg_dump**.
Restrict the destination ACL before running, encrypt off-host copies, keep the
environment secrets separately, and never commit or share the archive. A
failed command can leave an incomplete file: use only a successful, verified
archive. The verifier uses a repeatable-read snapshot and a newly generated
database name. It compares ordered row digests and counts for every public
table, then drops only the database it just created. It does not replace the
source. Verification requires temporary database creation privileges, not
required during ordinary web requests.

For an actual recovery, stop writes, preserve the failed deployment, provision
a new empty database and use PostgreSQL client settings or a protected passfile
for the intended destination. Never use --clean against the live database.

```powershell
$target = 'swastik_recovery_' + [guid]::NewGuid().ToString('N')
createdb --template=template0 $target
if ($LASTEXITCODE -ne 0) { throw 'Cannot create recovery target' }
pg_restore --exit-on-error --no-owner --no-privileges --dbname $target $archive
if ($LASTEXITCODE -ne 0) { throw 'Restore failed; do not switch traffic' }
```

Reapply role grants, point a separate instance of the matching build at that
database and check migrations, stock quantities, journal totals, open invoice
amounts, a known private download and a denied download. Compare with the
backup checkpoint. Invalidate restored sessions and rotate signing secrets
before reopening to users. Switch traffic only after reconciliation. If a
release fails, keep writes paused and return to the previous build with its
matching pre-migration database. Reconcile any post-backup writes before
cutover. Opening-lot and journal replay migrations are forward-only.

## Local jobs and handoffs

From backend, run `uv run python manage.py run_expenses` for due recurring
claims, `uv run python manage.py run_reminders` for private daily summaries
and `uv run python manage.py run_reports` for saved views. A host scheduler
can invoke these daily. Check exit status and retry failed jobs. Re-running
does not duplicate a posted period or daily summary. Jobs are not installed
on the host automatically. No automatic reimbursement or external mail.

Windows scan support requires Windows PowerShell and an installed Windows OCR
language. Only trusted synthetic documents should be used on this local build.
OCR runs with a timeout and temporary files, never via a remote provider.
No script policy bypass is required or attempted. On unsupported hosts use
selectable PDFs or text. Pillow is declared directly for product photo
validation, resizing and JPEG re-encoding.

Bank data enters through a reviewed CSV; invoice requests and shipment
manifests are private JSON downloads. EML reminder drafts include the invoice
PDF. Verify recipient, figures and terms before use. These are file handoffs,
not a bank feed, checkout, courier booking, or SMTP transport. No real provider,
public DNS, TLS certificate or hosting account was provisioned. Obtain the
provider contracts, credentials and deployment target separately before live
activation. Verify applicable local tax and payroll rules independently.

