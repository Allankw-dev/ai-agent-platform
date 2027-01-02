#Requires -Version 7.1
# Backs up the hosted database to this computer, encrypted (docs/backups.md). Needs Docker Desktop.
#
#   .\scripts\backup.ps1 -NewPassphrase    # once: makes the passphrase and copies it
#   .\scripts\backup.ps1                   # makes a backup
#   .\scripts\backup.ps1 -Drill            # proves the newest backup can be restored (changes nothing)
#   .\scripts\backup.ps1 -Restore          # puts the newest backup into a new, EMPTY database
#
# -File picks another backup for -Drill and -Restore; -Folder another folder. Passwords are asked
# for at hidden prompts and are not saved, shown, or put on a command line.
[CmdletBinding(DefaultParameterSetName = "Backup")]
param(
    [Parameter(ParameterSetName = "NewPassphrase", Mandatory)][switch]$NewPassphrase,
    [Parameter(ParameterSetName = "Drill", Mandatory)][switch]$Drill,
    [Parameter(ParameterSetName = "Restore", Mandatory)][switch]$Restore,
    [Parameter(ParameterSetName = "Drill")][Parameter(ParameterSetName = "Restore")][string]$File,
    [string]$Folder = (Join-Path $HOME "AckgateBackups")
)

$ErrorActionPreference = "Stop"
$image = "postgres:17"
$scripts = Join-Path (Split-Path $PSScriptRoot -Parent) "infrastructure"

function Stop-WithMessage {
    param([string]$Message)
    Write-Host $Message -ForegroundColor Red
    exit 1
}

function Read-Secret {
    param([string]$Prompt)
    $value = (Read-Host $Prompt -MaskInput).Trim()
    if (-not $value) { Stop-WithMessage "Nothing was entered." }
    return $value
}

# The address is asked for with its placeholder, so a real password never shows on the screen.
function Read-DatabaseAddress {
    $address = (Read-Host "Session pooler address from Supabase, Connect (with [YOUR-PASSWORD] in it)").Trim()
    if (-not $address.Contains("[YOUR-PASSWORD]")) {
        Stop-WithMessage "Copy the address while it still says [YOUR-PASSWORD]; the password is asked for next."
    }
    $password = Read-Secret "Password of the postgres user"
    return $address.Replace("[YOUR-PASSWORD]", [uri]::EscapeDataString($password))
}

function Get-BackupFile {
    if ($File) {
        if (-not (Test-Path -LiteralPath $File -PathType Leaf)) { Stop-WithMessage "There is no file $File." }
        return Get-Item -LiteralPath $File
    }
    $newest = Get-ChildItem -Path $Folder -Filter "ackgate-*.dump.gpg" -ErrorAction SilentlyContinue |
        Sort-Object Name | Select-Object -Last 1
    if (-not $newest) { Stop-WithMessage "There is no backup in $Folder yet." }
    return $newest
}

# Runs one of infrastructure/backup/*.sh. The secrets travel as environment variables.
function Invoke-BackupScript {
    param([string]$BackupFolder, [string[]]$Script, [string[]]$Options = @())
    docker run --rm @Options -e BACKUP_PASSPHRASE -v "${scripts}:/infrastructure:ro" `
        -v "${BackupFolder}:/backups" $image bash @Script
    if ($LASTEXITCODE -ne 0) { exit 1 }
}

if ($NewPassphrase) {
    $bytes = [System.Security.Cryptography.RandomNumberGenerator]::GetBytes(32)
    Set-Clipboard ([Convert]::ToHexString($bytes).ToLowerInvariant())
    Write-Host "A new passphrase is on the clipboard. Save it in your password manager now as"
    Write-Host """Ackgate backup passphrase"", then clear the clipboard: Set-Clipboard "" """
    Write-Host "Without it nobody, including you, can open the backups." -ForegroundColor Yellow
    exit 0
}

docker info --format "{{.ServerVersion}}" *> $null
if ($LASTEXITCODE -ne 0) { Stop-WithMessage "Docker Desktop is not running. Start it first." }

try {
    if ($Drill -or $Restore) {
        $backup = Get-BackupFile
        Write-Host "Backup: $($backup.FullName)"
        $target = "/backups/$($backup.Name)"
    }
    if ($Restore) {
        Write-Host "The target must be a new, empty database where infrastructure/supabase/setup.sql was run."
        $env:DATABASE_URL = Read-DatabaseAddress
    }
    elseif (-not $Drill) {
        New-Item -ItemType Directory -Force -Path $Folder | Out-Null
        $env:DATABASE_URL = Read-DatabaseAddress
    }
    $env:BACKUP_PASSPHRASE = Read-Secret "Backup passphrase"

    if ($Drill) {
        Invoke-BackupScript $backup.DirectoryName "/infrastructure/backup/drill.sh", $target "--network", "none"
    }
    elseif ($Restore) {
        Invoke-BackupScript $backup.DirectoryName "/infrastructure/backup/restore.sh", $target "-e", "DATABASE_URL"
    }
    else {
        Invoke-BackupScript (Resolve-Path $Folder).Path "/infrastructure/backup/backup.sh" "-e", "DATABASE_URL"
        Write-Host "Folder: $Folder"
    }
}
finally {
    Remove-Item Env:DATABASE_URL, Env:BACKUP_PASSPHRASE -ErrorAction SilentlyContinue
}
