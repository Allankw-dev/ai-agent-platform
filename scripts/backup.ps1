#Requires -Version 7.2
# Backs up the hosted database to this computer, encrypted (docs/backups.md). Needs Docker Desktop.
#
#   .\scripts\backup.ps1 -Setup            # once: saves the passwords, then backs up every day
#   .\scripts\backup.ps1                   # makes a backup now, and renews the daily task if there is one
#   .\scripts\backup.ps1 -Drill            # proves the newest backup can be restored (changes nothing)
#   .\scripts\backup.ps1 -Restore          # puts the newest backup into a new, EMPTY database
#   .\scripts\backup.ps1 -CopyPassphrase   # copies the passphrase, to keep a copy somewhere else
#   .\scripts\backup.ps1 -TurnOff          # stops the daily backup and forgets the database password
#
# The passwords are saved encrypted by Windows (DPAPI): only this Windows user on this computer can
# read them. They are never shown, logged or put on a command line.
[CmdletBinding(DefaultParameterSetName = "Backup")]
param(
    [Parameter(ParameterSetName = "Setup", Mandatory)][switch]$Setup,
    [Parameter(ParameterSetName = "Setup")][Parameter(ParameterSetName = "Scheduled")][ValidatePattern("^([01]\d|2[0-3]):[0-5]\d$")][string]$At = "20:00",
    [Parameter(ParameterSetName = "Scheduled", Mandatory)][switch]$Scheduled, # used by the daily task
    [Parameter(ParameterSetName = "Drill", Mandatory)][switch]$Drill,
    [Parameter(ParameterSetName = "Restore", Mandatory)][switch]$Restore,
    [Parameter(ParameterSetName = "CopyPassphrase", Mandatory)][switch]$CopyPassphrase,
    [Parameter(ParameterSetName = "TurnOff", Mandatory)][switch]$TurnOff,
    [Parameter(ParameterSetName = "Drill")][Parameter(ParameterSetName = "Restore")][string]$File,
    [string]$Folder = (Join-Path $HOME "AckgateBackups")
)

$ErrorActionPreference = "Stop"
# The daily run starts in another folder, so a relative path would mean another place there.
$Folder = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Folder).TrimEnd("\")
$image = "postgres:17"
$scripts = Join-Path (Split-Path $PSScriptRoot -Parent) "infrastructure"
$taskName = "Ackgate daily backup"
$appFolder = Join-Path $env:LOCALAPPDATA "Ackgate"
$settingsFile = Join-Path $appFolder "backup.clixml"
$logFile = Join-Path $appFolder "last-backup.log"
$doneFile = Join-Path $appFolder "last-success" # when a daily run last made a backup and tested it
$warnedFile = Join-Path $appFolder "last-warning"

function Write-Line {
    param([string]$Text, [string]$Color = "Gray")
    Write-Host $Text -ForegroundColor $Color
    if ($Scheduled) { Add-Content -LiteralPath $logFile -Value $Text }
}

# ---------- saved passwords ----------

function Get-Saved {
    param([ValidateSet("Address", "Passphrase")][string]$Name)
    if (-not (Test-Path -LiteralPath $settingsFile)) { return $null }
    $secret = (Import-Clixml -LiteralPath $settingsFile)[$Name]
    if ($secret) { return ConvertFrom-SecureString $secret -AsPlainText }
}

function Save-Settings {
    param([string]$Address, [string]$Passphrase)
    $settings = @{}
    if ($Address) { $settings.Address = ConvertTo-SecureString $Address -AsPlainText -Force }
    if ($Passphrase) { $settings.Passphrase = ConvertTo-SecureString $Passphrase -AsPlainText -Force }
    New-Item -ItemType Directory -Force -Path $appFolder | Out-Null
    # Written beside it first: a power cut must not leave half a file where the passphrase was.
    Export-Clixml -InputObject $settings -LiteralPath "$settingsFile.new"
    Move-Item -LiteralPath "$settingsFile.new" -Destination $settingsFile -Force
}

function Read-Secret {
    param([string]$Prompt)
    $value = (Read-Host $Prompt -MaskInput).Trim()
    if (-not $value) { throw "Nothing was entered." }
    return $value
}

# The address is asked for with its placeholder, so a real password never shows on the screen.
function Read-DatabaseAddress {
    $address = (Read-Host "Session pooler address from Supabase, Connect (as copied, without your password)").Trim()
    # Supabase has written both [YOUR-PASSWORD] and [YOUR-DATABASE-PASSWORD].
    $placeholder = [regex]::Match($address, "(?<=:)\[[A-Z-]+\](?=@)").Value
    if (-not $placeholder) {
        throw "Copy the address as Supabase shows it, with [YOUR-PASSWORD] still in it; the password is asked for next."
    }
    $password = Read-Secret "Password of the postgres user"
    return $address.Replace($placeholder, [uri]::EscapeDataString($password))
}

function Get-Passphrase {
    $saved = Get-Saved Passphrase
    if ($saved) { return $saved }
    return Read-Secret "Backup passphrase"
}

# ---------- backups ----------

function Get-NewestBackup {
    Get-ChildItem -Path $Folder -Filter "ackgate-*.dump.gpg" -ErrorAction SilentlyContinue |
        Sort-Object Name | Select-Object -Last 1
}

function Get-BackupFile {
    if ($File) {
        if (-not (Test-Path -LiteralPath $File -PathType Leaf)) { throw "There is no file $File." }
        return Get-Item -LiteralPath $File
    }
    $newest = Get-NewestBackup
    if (-not $newest) { throw "There is no backup in $Folder yet." }
    return $newest
}

function Start-Docker {
    docker info --format "{{.ServerVersion}}" *> $null
    if ($LASTEXITCODE -eq 0) { return }
    Write-Line "Starting Docker Desktop..."
    docker desktop start --timeout 300 *> $null
    docker info --format "{{.ServerVersion}}" *> $null
    if ($LASTEXITCODE -ne 0) { throw "Docker Desktop did not start. Open it, then try again." }
}

# Runs one of infrastructure/backup/*.sh. The secrets travel as environment variables.
function Invoke-BackupScript {
    param(
        [string]$BackupFolder, [string[]]$Script, [string]$Passphrase,
        [string]$Address, [string[]]$Options = @()
    )
    try {
        $env:BACKUP_PASSPHRASE = $Passphrase
        if ($Address) {
            $env:DATABASE_URL = $Address
            $Options += "-e", "DATABASE_URL"
        }
        docker run --rm @Options -e BACKUP_PASSPHRASE -v "${scripts}:/infrastructure:ro" `
            -v "${BackupFolder}:/backups" $image bash @Script 2>&1 | ForEach-Object { Write-Line "$_" }
        if ($LASTEXITCODE -ne 0) { throw "That did not work; the reason is above." }
    }
    finally {
        Remove-Item Env:DATABASE_URL, Env:BACKUP_PASSPHRASE -ErrorAction SilentlyContinue
    }
}

function Invoke-Backup {
    param([string]$Address, [string]$Passphrase)
    New-Item -ItemType Directory -Force -Path $Folder | Out-Null
    Invoke-BackupScript $Folder "/infrastructure/backup/backup.sh" $Passphrase $Address
}

function Invoke-Drill {
    param([System.IO.FileInfo]$Backup, [string]$Passphrase)
    Invoke-BackupScript $Backup.DirectoryName "/infrastructure/backup/drill.sh", "/backups/$($Backup.Name)" `
        $Passphrase -Options "--network", "none"
}

# ---------- every day ----------

function Register-DailyBackup {
    # Without "conhost --headless" a window opens, whatever -WindowStyle says, and closing it ends the
    # backup halfway.
    $arguments = "--headless `"$((Get-Command pwsh).Source)`" -NoProfile -NonInteractive " +
        "-ExecutionPolicy Bypass -File `"$PSCommandPath`" -Scheduled -At $At -Folder `"$Folder`""
    # Every hour it looks whether the day's backup was made: a run may have been cut off.
    $trigger = New-ScheduledTaskTrigger -Daily -At $At
    $trigger.Repetition = (New-ScheduledTaskTrigger -Once -At $At -RepetitionInterval (New-TimeSpan -Hours 1) `
            -RepetitionDuration (New-TimeSpan -Hours 23)).Repetition
    $task = @{
        TaskName    = $taskName
        Description = "Encrypted backup of the Ackgate database, tested each time (docs/backups.md)."
        Action      = New-ScheduledTaskAction -Execute "$env:SystemRoot\System32\conhost.exe" -Argument $arguments
        Trigger     = $trigger
        # A computer that was off at that time makes the backup as soon as it is on again.
        Settings    = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries `
            -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 3)
    }
    Register-ScheduledTask @task -Force | Out-Null
}

# After an update of this script the task in Windows is still the old one: a backup by hand renews it.
# One that keeps its backups in another folder is left alone.
function Update-DailyBackup {
    $task = Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
    if (-not $task -or -not $task.Actions[0].Arguments.Contains("-Folder `"$Folder`"")) { return }
    $script:At = ([datetime]$task.Triggers[0].StartBoundary).ToString("HH:mm")
    Register-DailyBackup
    Write-Line "The daily backup is on, at $At."
}

# The time of day has come since this file was last written (or it does not exist).
function Test-Due {
    param([string]$MarkFile)
    $due = [datetime]::Today.Add([timespan]$At)
    if ($due -gt (Get-Date)) { $due = $due.AddDays(-1) }
    return -not (Test-Path -LiteralPath $MarkFile) -or (Get-Item -LiteralPath $MarkFile).LastWriteTime -lt $due
}

function Set-Mark {
    param([string]$MarkFile)
    Set-Content -LiteralPath $MarkFile -Value (Get-Date -Format s)
}

# Nobody watches the daily run, so a failure must come to the person: silence would look like safety.
function Show-Failure {
    param([string]$Message)
    if (-not (Test-Due $warnedFile)) { return } # once a day is enough
    Set-Mark $warnedFile
    $newest = Get-NewestBackup
    $last = $newest ? "The newest backup is from $($newest.LastWriteTime.ToString('d MMMM, HH:mm'))." : "There is no backup yet."
    $text = "Today's Ackgate backup failed. $last`n`n$Message`n`nDetails: $logFile"
    (New-Object -ComObject WScript.Shell).Popup($text, 3600, "Ackgate backup", 0x30) | Out-Null
}

function Invoke-ScheduledBackup {
    if (-not (Test-Due $doneFile)) { return }
    New-Item -ItemType Directory -Force -Path $appFolder | Out-Null
    Set-Content -LiteralPath $logFile -Value "Started $(Get-Date -Format s)"
    $waits = 60, 300 # seconds: after waking up, the network and Docker may need a moment
    for ($try = 0; ; $try++) {
        try {
            $address, $passphrase = (Get-Saved Address), (Get-Saved Passphrase)
            if (-not $address -or -not $passphrase) { throw "No saved passwords. Run scripts\backup.ps1 -Setup." }
            Start-Docker
            Invoke-Backup $address $passphrase
            Invoke-Drill (Get-NewestBackup) $passphrase
            Set-Mark $doneFile
            return
        }
        catch {
            Write-Line $_.Exception.Message
            if ($try -ge $waits.Count) { Show-Failure $_.Exception.Message; throw }
            Start-Sleep -Seconds $waits[$try]
        }
    }
}

function Invoke-Setup {
    $passphrase = Get-Saved Passphrase
    if (-not $passphrase) {
        if (Get-NewestBackup) {
            $passphrase = Read-Secret "Passphrase of the backups already in $Folder"
        }
        else {
            $bytes = [System.Security.Cryptography.RandomNumberGenerator]::GetBytes(32)
            $passphrase = [Convert]::ToHexString($bytes).ToLowerInvariant()
        }
    }
    $address = Read-DatabaseAddress
    # Saved before it is used: no backup may exist that only a lost passphrase opens. The address is
    # saved once it has worked, so a typing mistake does not replace one that does.
    Save-Settings (Get-Saved Address) $passphrase
    Start-Docker
    Invoke-Backup $address $passphrase
    Save-Settings $address $passphrase
    Invoke-Drill (Get-NewestBackup) $passphrase
    Register-DailyBackup
    Write-Line ""
    Write-Line "Done. A backup is made and tested every day at $At, or when this computer is next on." Green
    Write-Line "You only hear about it if one fails. The backups are in $Folder."
    Write-Line "Keep one copy of the passphrase away from this computer: .\scripts\backup.ps1 -CopyPassphrase" Yellow
}

try {
    switch ($PSCmdlet.ParameterSetName) {
        "Setup" { Invoke-Setup }
        "Scheduled" { Invoke-ScheduledBackup }
        "Backup" {
            $address = Get-Saved Address
            if (-not $address) { $address = Read-DatabaseAddress }
            $passphrase = Get-Passphrase
            Start-Docker
            Invoke-Backup $address $passphrase
            Write-Line "Folder: $Folder"
            Update-DailyBackup
        }
        "Drill" {
            $backup = Get-BackupFile
            Write-Line "Backup: $($backup.FullName)"
            $passphrase = Get-Passphrase
            Start-Docker
            Invoke-Drill $backup $passphrase
        }
        "Restore" {
            $backup = Get-BackupFile
            Write-Line "Backup: $($backup.FullName)"
            Write-Line "The target must be a new, empty database where infrastructure/supabase/setup.sql was run."
            $address = Read-DatabaseAddress # never the saved one: that is the database we back up
            $passphrase = Get-Passphrase
            Start-Docker
            Invoke-BackupScript $backup.DirectoryName "/infrastructure/backup/restore.sh", "/backups/$($backup.Name)" `
                $passphrase $address
        }
        "CopyPassphrase" {
            $passphrase = Get-Saved Passphrase
            if (-not $passphrase) { throw "No passphrase is saved yet. Run scripts\backup.ps1 -Setup." }
            Set-Clipboard $passphrase
            Write-Line "The passphrase is on the clipboard. Paste it where only you can read it, away from this"
            Write-Line "computer, then clear the clipboard: Set-Clipboard "" """
        }
        "TurnOff" {
            Unregister-ScheduledTask -TaskName $taskName -Confirm:$false -ErrorAction SilentlyContinue
            # The passphrase stays: without it the backups already made could not be opened.
            $passphrase = Get-Saved Passphrase
            if ($passphrase) { Save-Settings -Passphrase $passphrase }
            Write-Line "The daily backup is off and the database password is forgotten."
            Write-Line "The passphrase and the backups in $Folder are kept."
        }
    }
    exit 0
}
catch {
    Write-Host $_.Exception.Message -ForegroundColor Red
    exit 1
}
