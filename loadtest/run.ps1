<#
Runs one load test against a fresh, separate copy of the stack (project "ackgate-load"), then prints
a short summary with pass/fail against the launch targets. Your own running app is not touched.

Run from the repository folder, for example:
  .\loadtest\run.ps1 -Users 600 -Rate 10 -Time 15m -Name rush

Results: loadtest\results\<Name>* (not committed). The summary is also saved as <Name>-summary.txt.
#>
param(
    [Parameter(Mandatory)][int]$Users,
    [Parameter(Mandatory)][double]$Rate,
    [Parameter(Mandatory)][ValidatePattern('^\d+[smh]$')][string]$Time,
    [Parameter(Mandatory)][ValidatePattern('^[a-z0-9-]+$')][string]$Name,
    [int]$ApiWorkers = 4,
    [int]$WorkerConcurrency = 12
)
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
$compose = 'loadtest/compose.yml'
New-Item -ItemType Directory -Force loadtest/results | Out-Null

# A fresh vault key for this run only. It is never written down.
$bytes = [byte[]]::new(32)
[Security.Cryptography.RandomNumberGenerator]::Fill($bytes)
$env:LOAD_CREDENTIAL_KEY = [Convert]::ToBase64String($bytes).Replace('+', '-').Replace('/', '_')
$env:API_WORKERS = "$ApiWorkers"
$env:WORKER_CONCURRENCY = "$WorkerConcurrency"

Write-Host "1/4 Starting a fresh load stack (API processes: $ApiWorkers, worker slots: $WorkerConcurrency)..."
docker compose -f $compose down -v *> $null
# A test stopped with Ctrl+C leaves its simulated people running: they would load this test too.
docker ps -aq --filter 'label=com.docker.compose.project=ackgate-load' | ForEach-Object { docker rm -f $_ *> $null }
docker compose -f $compose up -d --build *> "loadtest/results/$Name-build.txt"
if ($LASTEXITCODE -ne 0) { throw "The stack did not start: see loadtest/results/$Name-build.txt" }
$deadline = (Get-Date).AddMinutes(5)
while ($true) {
    try {
        if ((Invoke-WebRequest http://127.0.0.1:8100/api/v1/health/ready -TimeoutSec 3).Content -match 'ready') { break }
    } catch { }
    if ((Get-Date) -gt $deadline) { throw 'The API did not become ready within 5 minutes.' }
    Start-Sleep 2
}

docker compose -f $compose exec -T db psql -U app -d agentplatform -qc 'create extension if not exists pg_stat_statements' *> $null

Write-Host "2/4 Load test: $Users people, $Rate new per second, for $Time (started $(Get-Date -Format HH:mm))..."
docker compose -f $compose run --rm -T locust -f /loadtest/locustfile.py --host http://api:8000 `
    --headless -u $Users -r $Rate -t $Time --only-summary `
    --csv "/loadtest/results/$Name" --html "/loadtest/results/$Name.html" *> "loadtest/results/$Name-locust.txt"

Write-Host '3/4 Letting the last runs finish (up to 5 minutes)...'
for ($i = 0; $i -lt 60; $i++) {
    $open = docker compose -f $compose exec -T db psql -U app -d agentplatform -tAc `
        "select count(*) from agent_runs where status::text in ('queued','running')"
    if ("$open".Trim() -eq '0') { break }
    Start-Sleep 5
}

Write-Host '4/4 Checking the data and writing the summary...'
docker compose -f $compose exec -T api python /loadtest/check.py *> "loadtest/results/$Name-check.json"
docker compose -f $compose exec -T fakes python -c "import urllib.request;print(urllib.request.urlopen('http://localhost:9999/stats').read().decode())" *> "loadtest/results/$Name-fakes.json"
docker stats --no-stream --format '{{.Name}} {{.CPUPerc}} {{.MemUsage}}' | Select-String ackgate-load | Out-File "loadtest/results/$Name-resources.txt"
$topQueries = "select calls, round(mean_exec_time::numeric, 1) as mean_ms, round(max_exec_time::numeric) as max_ms, " +
    "round((total_exec_time / 1000)::numeric, 1) as total_s, left(regexp_replace(query, '\s+', ' ', 'g'), 110) as query " +
    "from pg_stat_statements where query not ilike '%pg_stat_statements%' order by total_exec_time desc limit 12"
docker compose -f $compose exec -T db psql -U app -d agentplatform -c $topQueries *> "loadtest/results/$Name-queries.txt"
docker compose -f $compose exec -T api python /loadtest/summary.py $Name $Users $ApiWorkers $WorkerConcurrency | Tee-Object "loadtest/results/$Name-summary.txt"

docker compose -f $compose down -v *> $null
Write-Host "Done. The load stack is stopped. Paste the summary above (also in loadtest\results\$Name-summary.txt)."
