# Run once from the repository root. Never reuse an existing data directory.
$ErrorActionPreference = 'Stop'
if ((Test-Path .env) -or (Test-Path .local)) { throw 'Existing .env or .local; see README for restart commands.' }
function New-LocalSecret {
    $bytes = New-Object byte[] 32
    [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
    return [BitConverter]::ToString($bytes).Replace('-', '')
}
New-Item -ItemType Directory .local | Out-Null
$adminPassword = New-LocalSecret
$appPassword = New-LocalSecret
Set-Content .local/admin-password $adminPassword -Encoding ascii
initdb -D .local/data -U postgres -A scram-sha-256 --pwfile=.local/admin-password -E UTF8 --locale=C
if ($LASTEXITCODE) { throw 'initdb failed' }
pg_ctl -D .local/data -l .local/postgres.log -o "-h 127.0.0.1 -p 55432" -w start
if ($LASTEXITCODE) { throw 'PostgreSQL startup failed' }
$previousPassword = $env:PGPASSWORD
try {
    $env:PGPASSWORD = $adminPassword
    @"
CREATE ROLE swastik LOGIN CREATEDB PASSWORD '$appPassword';
CREATE DATABASE swastik_erp OWNER swastik;
"@ | psql -X -w -h 127.0.0.1 -p 55432 -U postgres -d postgres -v ON_ERROR_STOP=1
    if ($LASTEXITCODE) { throw 'Database setup failed' }
} finally {
    $env:PGPASSWORD = $previousPassword
}
$template = Get-Content .env.example -Raw
$template.Replace('CHANGE_ME', $appPassword).Replace('DJANGO_SECRET_KEY=', "DJANGO_SECRET_KEY=$(New-LocalSecret)").Replace('DEMO_TRADERS_PASSWORD=', "DEMO_TRADERS_PASSWORD=$(New-LocalSecret)").Replace('DEMO_SUPPLY_PASSWORD=', "DEMO_SUPPLY_PASSWORD=$(New-LocalSecret)") | Set-Content .env -Encoding ascii
