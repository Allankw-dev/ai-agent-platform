<#
Crash recovery under load: while 60 people use the app, kill the worker, then the database, then
the API (each with SIGKILL, no warning), bring each back, and check afterwards that no run was
lost, none ran a tool twice and no quota was overrun.

Run from the repository folder:  .\loadtest\crash.ps1
Takes about 15 minutes. Uses the same separate "ackgate-load" stack as run.ps1, so do not run
both at once. Results: loadtest\results\crash-*.
#>
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
$files = @('-f', 'loadtest/compose.yml', '-f', 'loadtest/compose.crash.yml')
$name = 'crash'
New-Item -ItemType Directory -Force loadtest/results | Out-Null
$log = "loadtest/results/$name-timeline.txt"
function Write-Step([string]$text) {
    $line = "$(Get-Date -Format HH:mm:ss) $text"
    Write-Host $line
    Add-Content $log $line
}
function Wait-Ready([string]$what) {
    $start = Get-Date
    while ($true) {
        try {
            if ((Invoke-WebRequest http://127.0.0.1:8100/api/v1/health/ready -TimeoutSec 3).Content -match 'ready') { break }
        } catch { }
        if (((Get-Date) - $start).TotalMinutes -gt 5) { throw "Not ready 5 minutes after $what." }
        Start-Sleep 1
    }
    Write-Step ("ready again {0:N0} s after {1}" -f ((Get-Date) - $start).TotalSeconds, $what)
}

$bytes = [byte[]]::new(32)
[Security.Cryptography.RandomNumberGenerator]::Fill($bytes)
$env:LOAD_CREDENTIAL_KEY = [Convert]::ToBase64String($bytes).Replace('+', '-').Replace('/', '_')
$env:API_WORKERS = '4'
$env:WORKER_CONCURRENCY = '12'
Remove-Item $log -ErrorAction SilentlyContinue

Write-Step 'starting a fresh stack (database on a volume)'
docker compose @files down -v *> $null
docker ps -aq --filter 'label=com.docker.compose.project=ackgate-load' | ForEach-Object { docker rm -f $_ *> $null }
docker compose @files up -d --build *> "loadtest/results/$name-build.txt"
if ($LASTEXITCODE -ne 0) { throw "The stack did not start: see loadtest/results/$name-build.txt" }
Wait-Ready 'start'
docker compose @files exec -T db psql -U app -d agentplatform -qc 'create extension if not exists pg_stat_statements' *> $null

Write-Step 'load: 60 people for 9 minutes'
$locust = Start-Process docker -NoNewWindow -PassThru -RedirectStandardOutput "loadtest/results/$name-locust.txt" `
    -RedirectStandardError "loadtest/results/$name-locust-err.txt" -ArgumentList (@('compose') + $files + @(
        'run', '--rm', '-T', 'locust', '-f', '/loadtest/locustfile.py', '--host', 'http://api:8000', '--headless',
        '-u', '60', '-r', '2', '-t', '9m', '--only-summary', '--csv', "/loadtest/results/$name", '--html', "/loadtest/results/$name.html"))

Start-Sleep 120
Write-Step 'KILL worker (runs in progress lose their worker)'
docker compose @files kill -s SIGKILL worker *> $null
Start-Sleep 20
docker compose @files start worker *> $null
Write-Step 'worker started again'

Start-Sleep 90
Write-Step 'KILL database'
docker compose @files kill -s SIGKILL db *> $null
Start-Sleep 10
docker compose @files start db *> $null
Write-Step 'database started again'
Wait-Ready 'the database crash'

Start-Sleep 90
Write-Step 'KILL API'
docker compose @files kill -s SIGKILL api *> $null
Start-Sleep 5
docker compose @files start api *> $null
Write-Step 'API started again'
Wait-Ready 'the API crash'

Write-Step 'waiting for the load to finish'
$locust.WaitForExit()
Write-Step 'load finished; letting interrupted runs be recovered (up to 10 minutes)'
for ($i = 0; $i -lt 120; $i++) {
    $open = docker compose @files exec -T db psql -U app -d agentplatform -tAc `
        "select count(*) from agent_runs where status::text in ('queued','running')"
    if ("$open".Trim() -eq '0') { break }
    Start-Sleep 5
}
Write-Step ("runs still queued or running: {0}" -f "$open".Trim())

# Anything still open is a finding: keep what it needs to be understood.
docker compose @files exec -T db psql -U app -d agentplatform -c `
    "select id, status, attempt, created_at, started_at, heartbeat_at, last_resumed_at from agent_runs where status::text in ('queued','running')" `
    *> "loadtest/results/$name-open-runs.txt"
docker compose @files exec -T db psql -U app -d agentplatform -c `
    "select e.run_id, e.seq, e.type, e.created_at from run_events e join agent_runs r on r.id = e.run_id where r.status::text in ('queued','running') order by e.run_id, e.seq" `
    *> "loadtest/results/$name-open-run-events.txt"
docker compose @files logs --no-color --timestamps worker scheduler *> "loadtest/results/$name-worker.log"
docker compose @files exec -T api python /loadtest/check.py *> "loadtest/results/$name-check.json"
docker compose @files exec -T api python /loadtest/summary.py $name 60 4 12 | Tee-Object "loadtest/results/$name-summary.txt"
Write-Host '-- timeline:'
Get-Content $log
docker compose @files down -v *> $null
Write-Host 'Done. The stack is stopped. Paste everything above.'
