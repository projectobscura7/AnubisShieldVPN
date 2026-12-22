param(
    # Time-of-day to run the backup (24h format)
    [string]$RunAt = "02:00",

    # Remove the scheduled task instead of creating it
    [switch]$Unregister
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$taskName   = "AnubisShieldVPN-DailyBackup"
$scriptPath = (Resolve-Path "$PSScriptRoot\backup-database.ps1").Path
$repoRoot   = (Resolve-Path "$PSScriptRoot\..").Path

function Write-Ok([string]$msg) { Write-Host "  OK $msg" -ForegroundColor Green }
function Write-Warn([string]$msg) { Write-Host "  WARN $msg" -ForegroundColor Yellow }
function Write-Fail([string]$msg) { Write-Host "  FAIL $msg" -ForegroundColor Red }

Write-Host ""
Write-Host "AnubisShield VPN - Backup Scheduler" -ForegroundColor Cyan
Write-Host ""

# ─── unregister mode ──────────────────────────────────────────────────────────
if ($Unregister) {
    if (Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue) {
        Unregister-ScheduledTask -TaskName $taskName -Confirm:$false
        Write-Ok "Scheduled task '$taskName' removed."
    } else {
        Write-Warn "Scheduled task '$taskName' does not exist."
    }
    Write-Host ""
    exit 0
}

# ─── require ANUBIS_POSTGRES_PASSWORD to be set now ───────────────────────────
$pgPass = [Environment]::GetEnvironmentVariable("ANUBIS_POSTGRES_PASSWORD", "User")
if ([string]::IsNullOrWhiteSpace($pgPass)) {
    # Also check machine scope
    $pgPass = [Environment]::GetEnvironmentVariable("ANUBIS_POSTGRES_PASSWORD", "Machine")
}
if ([string]::IsNullOrWhiteSpace($pgPass)) {
    Write-Fail "ANUBIS_POSTGRES_PASSWORD is not set as a persistent User or Machine environment variable."
    Write-Host ""
    Write-Host "  The scheduled task runs without an interactive shell, so the password must" -ForegroundColor Yellow
    Write-Host "  be stored persistently. Set it once with:" -ForegroundColor Yellow
    Write-Host '  [Environment]::SetEnvironmentVariable("ANUBIS_POSTGRES_PASSWORD", "<password>", "User")' -ForegroundColor White
    Write-Host ""
    exit 1
}

# ─── build Task Scheduler objects ─────────────────────────────────────────────
$pwshExe = (Get-Command powershell.exe -ErrorAction SilentlyContinue).Source
if (-not $pwshExe) { $pwshExe = "powershell.exe" }

# The action: run backup-database.ps1, redirect output to a log file
$logDir  = Join-Path $repoRoot "backups\logs"
$logFile = Join-Path $logDir "backup-scheduled.log"

$scriptBlock = @"
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned -Force
if (-not (Test-Path '$logDir')) { New-Item -ItemType Directory -Path '$logDir' | Out-Null }
`$ts = Get-Date -Format 'yyyy-MM-dd HH:mm:ss'
Add-Content -Path '$logFile' -Value "`n[`$ts] Starting scheduled backup"
try {
    & '$scriptPath' 2>&1 | Tee-Object -Append -FilePath '$logFile'
    Add-Content -Path '$logFile' -Value "[`$ts] Backup completed OK"
} catch {
    Add-Content -Path '$logFile' -Value "[`$ts] BACKUP FAILED: `$_"
    exit 1
}
"@

$encodedCmd = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($scriptBlock))

$action  = New-ScheduledTaskAction `
    -Execute $pwshExe `
    -Argument "-NonInteractive -EncodedCommand $encodedCmd" `
    -WorkingDirectory $repoRoot

$trigger = New-ScheduledTaskTrigger -Daily -At $RunAt

$settings = New-ScheduledTaskSettingsSet `
    -ExecutionTimeLimit (New-TimeSpan -Hours 1) `
    -StartWhenAvailable `
    -RunOnlyIfNetworkAvailable:$false `
    -WakeToRun:$false

$principal = New-ScheduledTaskPrincipal `
    -UserId ([Environment]::UserName) `
    -LogonType Interactive `
    -RunLevel Limited

# ─── register (or update) ─────────────────────────────────────────────────────
$existing = Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue

if ($existing) {
    Set-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger -Settings $settings | Out-Null
    Write-Ok "Existing task '$taskName' updated to run at $RunAt."
} else {
    Register-ScheduledTask `
        -TaskName  $taskName `
        -Action    $action `
        -Trigger   $trigger `
        -Settings  $settings `
        -Principal $principal `
        -Description "Daily PostgreSQL backup for AnubisShield VPN" | Out-Null
    Write-Ok "Scheduled task '$taskName' created."
}

Write-Host ""
Write-Host ("  Schedule  : daily at $RunAt") -ForegroundColor White
Write-Host ("  Script    : $scriptPath") -ForegroundColor White
Write-Host ("  Log file  : $logFile") -ForegroundColor White
Write-Host ""
Write-Host "  To remove the task:" -ForegroundColor DarkGray
Write-Host "    .\scripts\schedule-backup.ps1 -Unregister" -ForegroundColor DarkGray
Write-Host "  To run it immediately:" -ForegroundColor DarkGray
Write-Host "    Start-ScheduledTask -TaskName '$taskName'" -ForegroundColor DarkGray
Write-Host ""
