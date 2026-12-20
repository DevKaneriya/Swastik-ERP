# Run against a provisioned PostgreSQL test environment. Never publish credentials.
$ErrorActionPreference = 'Stop'
function Invoke-CheckedProcess([string]$Program, [string[]]$Arguments) {
    & $Program @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Program failed with status $LASTEXITCODE" }
}
Push-Location (Join-Path $PSScriptRoot '../frontend')
try {
    Invoke-CheckedProcess npm.cmd @('ci')
    Invoke-CheckedProcess npm.cmd @('run','build')
    Invoke-CheckedProcess npx.cmd @('tsc','-p','tsconfig.spec.json','--noEmit')
    Invoke-CheckedProcess npx.cmd @('prettier','--check','src','e2e')
    Set-Location ../backend
    Invoke-CheckedProcess uv @('sync','--locked')
    Invoke-CheckedProcess uv @('run','ruff','check','.')
    Invoke-CheckedProcess uv @('run','ruff','format','--check','.')
    Invoke-CheckedProcess uv @('run','python','manage.py','check','--deploy','--settings=config.production','--fail-level','WARNING')
    Invoke-CheckedProcess uv @('run','python','manage.py','makemigrations','--check','--dry-run')
    Invoke-CheckedProcess uv @('run','python','manage.py','spectacular','--validate','--fail-on-warn','--file',(Join-Path $env:TEMP 'swastik-schema.yaml'))
    Invoke-CheckedProcess uv @('run','pytest','-q','tests','e2e')
} finally { Pop-Location }
