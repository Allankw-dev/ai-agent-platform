#Requires -Version 7.2
# Tests backup.ps1 against a throwaway database. Windows only, needs Docker; scripts/check.ps1 runs it.
# The prompts, the clipboard, the warning window and the Windows scheduler are stand-ins, and the
# saved passwords and backups go to a temporary folder, so nothing of yours is read or changed.
# What the backup files themselves hold is tested by infrastructure/backup/test.sh.
param([string]$ApiImage) # an image of the backend, for its migrations; built when left out
$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot -Parent
$backup = Join-Path $PSScriptRoot "backup.ps1"
$id = "ackgate-auto-backup-test-$PID"
$work = Join-Path ([IO.Path]::GetTempPath()) $id
$folder = Join-Path $work "My Backups" # a space, as in many Windows user names
$password = "p@ss/w:rd%1" # characters that must be escaped inside an address
$realLocalAppData = $env:LOCALAPPDATA
$failures = 0
$global:registered = $null

function Test-That {
    param([string]$Name, [bool]$Passed, [string]$Detail)
    if ($Passed) { Write-Host "ok    $Name"; return }
    $script:failures++
    Write-Host "FAIL  $Name`n$Detail" -ForegroundColor Red
}

# ---------- stand-ins (a function wins over a cmdlet with the same name) ----------
# Loaded first: loading it later would put the real commands back over the stand-ins.
Import-Module ScheduledTasks
$global:answers = [Collections.Generic.Queue[string]]::new()
$global:clipboard, $global:task, $global:removed, $global:warnings = $null, $null, $null, @()
function global:Read-Host {
    param([Parameter(Position = 0)][string]$Prompt, [switch]$MaskInput)
    if ($global:answers.Count -eq 0) { throw "Unexpected question: $Prompt" }
    $global:answers.Dequeue()
}
function global:Set-Clipboard { param([Parameter(Position = 0)][string]$Value) $global:clipboard = $Value }
function global:Register-ScheduledTask {
    param($TaskName, $Description, $Action, $Trigger, $Settings, [switch]$Force)
    $global:task = @{ Name = $TaskName; Action = $Action; Trigger = $Trigger; Settings = $Settings }
    $global:registered = $global:task
}
# Yours must not be seen or changed: the script finds the one it registered above, if any.
function global:Get-ScheduledTask {
    [CmdletBinding()]param($TaskName)
    if ($global:registered) { @{ Triggers = @($global:registered.Trigger); Actions = @($global:registered.Action) } }
}
function global:Unregister-ScheduledTask {
    [CmdletBinding(SupportsShouldProcess)]param($TaskName)
    $global:removed = $TaskName
}
function global:Start-Sleep { param($Seconds) }
function global:New-Object {
    param([string]$ComObject)
    [pscustomobject]@{} | Add-Member -PassThru ScriptMethod Popup { $global:warnings += $args[0]; 1 }
}

foreach ($name in "Read-Host", "Set-Clipboard", "Get-ScheduledTask", "Register-ScheduledTask", "Unregister-ScheduledTask", "New-Object") {
    if ((Get-Command $name).ScriptBlock.File -ne $PSCommandPath) { throw "The stand-in for $name is not in force." }
}

function Invoke-Backup {
    param([hashtable]$With = @{}, [string[]]$Answers = @())
    $global:answers.Clear()
    $Answers | ForEach-Object { $global:answers.Enqueue($_) }
    $global:LASTEXITCODE = 0
    $output = (& $backup @With -Folder $folder *>&1 | Out-String)
    [pscustomobject]@{ Worked = $LASTEXITCODE -eq 0; Output = $output }
}
function Get-Count { @(Get-ChildItem $folder -Filter *.dump.gpg -ErrorAction SilentlyContinue).Count }
function Invoke-Sql { param([string]$Database, [string]$Sql) $Sql | docker exec -i "$id-db" psql -X -q -At -v ON_ERROR_STOP=1 -U postgres -d $Database }

try {
    New-Item -ItemType Directory -Force $work | Out-Null
    $env:LOCALAPPDATA = Join-Path $work "AppData"
    $doneFile = Join-Path $env:LOCALAPPDATA "Ackgate/last-success"

    # A migrated database that accepts encrypted connections, as Supabase does.
    if (-not $ApiImage) { $ApiImage = docker build --quiet (Join-Path $root "backend") }
    docker network create $id | Out-Null
    docker run -d --name "$id-db" --network $id -p "127.0.0.1::5432" -e "POSTGRES_PASSWORD=$password" postgres:17 | Out-Null
    for ($i = 0; $i -lt 60; $i++) {
        docker exec "$id-db" pg_isready -q -h 127.0.0.1 -U postgres
        if ($LASTEXITCODE -eq 0) { break }
        [Threading.Thread]::Sleep(500)
    }
    docker exec -u postgres "$id-db" bash -c 'cd $PGDATA && openssl req -x509 -newkey rsa:2048 -nodes -subj /CN=test -keyout server.key -out server.crt 2>/dev/null && chmod 600 server.key'
    if ($LASTEXITCODE -ne 0) { throw "Could not make a certificate for the test database." }
    Invoke-Sql postgres "CREATE ROLE anon; CREATE ROLE authenticated; CREATE ROLE agent_app LOGIN PASSWORD 'test' NOSUPERUSER NOBYPASSRLS; ALTER SYSTEM SET ssl = on; SELECT pg_reload_conf();" | Out-Null
    $setup = (Get-Content (Join-Path $root "infrastructure/supabase/setup.sql") -Raw) -replace "(?ms)^CREATE ROLE agent_app.*?;\r?$", ""
    foreach ($database in "live", "empty") {
        Invoke-Sql postgres "CREATE DATABASE $database"
        Invoke-Sql $database ($setup -replace "ON DATABASE postgres", "ON DATABASE $database") | Out-Null
    }
    $owner = "postgresql+psycopg://postgres:$([uri]::EscapeDataString($password))@$id-db:5432/live"
    docker run --rm --network $id -e "MIGRATION_DATABASE_URL=$owner" $ApiImage alembic upgrade head 2>$null
    if ($LASTEXITCODE -ne 0) { throw "The migrations did not run on the test database." }
    Invoke-Sql live "INSERT INTO organizations (id, name, slug) VALUES (gen_random_uuid(), 'Test', 'test');"
    $port = (docker port "$id-db" 5432).Split(":")[-1]
    $address = "postgresql://postgres:[YOUR-PASSWORD]@host.docker.internal:$port"

    # ---------- setup ----------
    $run = Invoke-Backup @{ Setup = $true } "$address/live".Replace("[YOUR-PASSWORD]", "typed-in")
    Test-That "An address that already holds a password is refused" (-not $run.Worked -and $run.Output -match "still in it") $run.Output
    Test-That "A failed setup schedules nothing" ($null -eq $global:task)

    # Supabase words the placeholder in two ways: this one here, the other in the restore below.
    $run = Invoke-Backup @{ Setup = $true; At = "21:30" } "$address/live".Replace("YOUR-PASSWORD", "YOUR-DATABASE-PASSWORD"), $password
    Test-That "Setup makes a backup and proves it restores" ($run.Worked -and (Get-Count) -eq 1 -and $run.Output -match "PASSED") $run.Output
    Test-That "It runs every day at the chosen time" ($global:task.Name -eq "Ackgate daily backup" -and ([datetime]$global:task.Trigger.StartBoundary).ToString("HH:mm") -eq "21:30") "$($global:task.Trigger.StartBoundary)"
    Test-That "No window opens that someone could close, which would end the backup" ($global:task.Action.Execute -like "*\conhost.exe" -and $global:task.Action.Arguments -like "--headless *pwsh.exe*") $global:task.Action.Arguments
    Test-That "It looks again every hour, in case a run was cut off" ($global:task.Trigger.Repetition.Interval -eq "PT1H") $global:task.Trigger.Repetition.Interval
    Test-That "A missed time is caught up, also on battery" ($global:task.Settings.StartWhenAvailable -and -not $global:task.Settings.DisallowStartIfOnBatteries)

    $copy = Invoke-Backup @{ CopyPassphrase = $true }
    $passphrase = $global:clipboard
    Test-That "The passphrase can be copied but is not shown" ($passphrase.Length -eq 64 -and -not $copy.Output.Contains($passphrase)) $copy.Output
    $secrets = $password, [uri]::EscapeDataString($password), $passphrase
    $saved = Get-ChildItem $env:LOCALAPPDATA -Recurse -File | Get-Content -Raw | Out-String
    Test-That "Saved passwords are encrypted" ($saved -match "Passphrase" -and -not ($secrets | Where-Object { $saved.Contains($_) }))
    Test-That "Setup shows no password" (-not ($secrets | Where-Object { $run.Output.Contains($_) }))

    # ---------- every day ----------
    # The very command line that Windows would run, in a process of its own.
    [Threading.Thread]::Sleep(1000) # file names hold the second
    $process = Start-Process $global:task.Action.Execute $global:task.Action.Arguments -Wait -PassThru -WindowStyle Hidden
    $logFile = Join-Path $env:LOCALAPPDATA "Ackgate/last-backup.log"
    $log = Get-Content $logFile -Raw
    Test-That "The daily run needs nobody, and tests its backup" ($process.ExitCode -eq 0 -and (Get-Count) -eq 2 -and $log -match "PASSED") $log
    Start-Process $global:task.Action.Execute $global:task.Action.Arguments -Wait -WindowStyle Hidden
    Test-That "Once the day's backup is made, the hourly look does nothing" ((Get-Count) -eq 2 -and (Get-Content $logFile -Raw) -eq $log)
    Test-That "The log holds no password" (-not ($secrets | Where-Object { $log.Contains($_) }))

    $run = Invoke-Backup @{ Setup = $true } "$address/live", "wrong"
    Test-That "A wrong password fails the setup" (-not $run.Worked) $run.Output
    $global:task = $null
    $run = Invoke-Backup
    Test-That "A backup by hand renews the daily task, at the same time of day" ($global:task -and ([datetime]$global:task.Trigger.StartBoundary).ToString("HH:mm") -eq "21:30")
    Test-That "and the password that works is kept" ($run.Worked -and (Get-Count) -eq 3) $run.Output

    # ---------- restore ----------
    $run = Invoke-Backup @{ Restore = $true } "$address/empty", $password
    $rows = Invoke-Sql empty "SELECT count(*) FROM organizations"
    Test-That "Restore asks where to, and brings the rows back" ($run.Worked -and $rows -eq "1" -and $global:answers.Count -eq 0) $run.Output

    # ---------- when it fails ----------
    docker stop -t 1 "$id-db" | Out-Null
    # As if yesterday's had been the last one: a run that was cut off leaves it that way too.
    (Get-Item $doneFile).LastWriteTime = (Get-Date).AddDays(-2)
    $run = Invoke-Backup @{ Scheduled = $true }
    Test-That "A daily run that fails says so, once, with the date of the newest backup" (
        -not $run.Worked -and $global:warnings.Count -eq 1 -and $global:warnings[0] -match "failed[\s\S]*newest backup is from") "$($global:warnings)`n$($run.Output)"
    Test-That "It tries three times first" (([regex]::Matches($run.Output, "Cannot reach the database")).Count -eq 3) $run.Output
    Invoke-Backup @{ Scheduled = $true } | Out-Null
    Test-That "The next hour tries again without a second warning" ($global:warnings.Count -eq 1)
    Test-That "It leaves no half-made file" ((Get-Count) -eq 3 -and @(Get-ChildItem $folder).Count -eq 3)

    # ---------- turning it off ----------
    $run = Invoke-Backup @{ TurnOff = $true }
    Test-That "Turning it off removes the daily run" ($run.Worked -and $global:removed -eq "Ackgate daily backup") $run.Output
    $run = Invoke-Backup
    Test-That "and forgets the database password" ($run.Output -match "Unexpected question: Session pooler") $run.Output
    $run = Invoke-Backup @{ Drill = $true }
    Test-That "but the backups can still be opened" ($run.Worked -and $run.Output -match "PASSED") $run.Output
}
finally {
    $env:LOCALAPPDATA = $realLocalAppData
    docker rm -f -v "$id-db" *> $null
    docker network rm $id *> $null
    Remove-Item $work -Recurse -Force -ErrorAction SilentlyContinue
    "Read-Host", "Set-Clipboard", "Get-ScheduledTask", "Register-ScheduledTask", "Unregister-ScheduledTask", "Start-Sleep", "New-Object" |
        ForEach-Object { Remove-Item "Function:\global:$_" -ErrorAction SilentlyContinue }
}

if ($failures) { Write-Host "$failures failed." -ForegroundColor Red; exit 1 }
Write-Host "All passed." -ForegroundColor Green
exit 0
