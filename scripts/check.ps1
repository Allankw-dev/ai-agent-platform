# Runs the checks that GitHub CI runs, on this computer, for free.
#
# Usage (from anywhere, with Docker Desktop and the stack running):
#   .\scripts\check.ps1            # everything except the browser tests (slow: full backend suite)
#   .\scripts\check.ps1 -Quick     # lint, types, formatting and frontend tests only
#   .\scripts\check.ps1 -E2E       # everything, plus the Playwright browser tests
#
# It changes no data. The backend tests use their own throwaway databases. CI also takes the
# migrations down and up on an empty database; doing that here would erase your development data,
# so it is left out (tests/integration/test_migrations.py does it on a throwaway database instead).
# Every check runs even if an earlier one fails. The exit code is 1 if anything failed.
param(
    [switch]$Quick,
    [switch]$E2E
)

$ErrorActionPreference = "Continue"
$root = Split-Path $PSScriptRoot -Parent
$results = @()

function Invoke-Check {
    param([string]$Name, [scriptblock]$Command)
    Write-Host ""
    Write-Host "=== $Name" -ForegroundColor Cyan
    $global:LASTEXITCODE = 0
    $watch = [System.Diagnostics.Stopwatch]::StartNew()
    & $Command | Out-Host
    $passed = $LASTEXITCODE -eq 0
    $script:results += [pscustomobject]@{
        Check   = $Name
        Result  = if ($passed) { "pass" } else { "FAIL" }
        Seconds = [int]$watch.Elapsed.TotalSeconds
    }
}

Push-Location $root
try {
    docker compose exec -T api python -c "pass"
    if ($LASTEXITCODE -ne 0) {
        Write-Host "The stack is not running. Start it first: docker compose up -d" -ForegroundColor Red
        exit 1
    }

    Invoke-Check "Backend lint" { docker compose exec -T api ruff check . }
    Invoke-Check "Backend format" { docker compose exec -T api ruff format --check . }
    Invoke-Check "Backend types" { docker compose exec -T api mypy app tests }
    Invoke-Check "Models match migrations" { docker compose exec -T api alembic check }
    if (-not $Quick) {
        Invoke-Check "Backend tests" { docker compose exec -T -e REQUIRE_DB=1 api pytest -q }
        Invoke-Check "Compose file" { docker compose config --quiet }
        Invoke-Check "Backend image" { docker build --quiet ./backend }
        Invoke-Check "Automatic backups" { pwsh -NoProfile -File ./scripts/backup.tests.ps1 }
    }

    Push-Location (Join-Path $root "frontend")
    try {
        Invoke-Check "Frontend lint" { npm run lint }
        Invoke-Check "Frontend types" { npm run typecheck }
        # "auto" accepts Windows line endings; Git stores the files with Linux ones, as CI sees them.
        Invoke-Check "Frontend format" { npx prettier --check --end-of-line auto src e2e }
        Invoke-Check "Frontend tests" { npm test }
        if (-not $Quick) {
            Invoke-Check "Frontend build" { npm run build }
        }
        if ($E2E) {
            Invoke-Check "Browser tests" { npm run test:e2e }
        }
    }
    finally { Pop-Location }
}
finally { Pop-Location }

$results | Format-Table -AutoSize | Out-Host
$failed = @($results | Where-Object { $_.Result -eq "FAIL" })
if ($failed.Count -gt 0) {
    Write-Host "$($failed.Count) check(s) failed. Scroll up to see why." -ForegroundColor Red
    exit 1
}
Write-Host "All checks passed." -ForegroundColor Green
exit 0
