<#
.SYNOPSIS
    Sync the mobile app source to the clean build path, rebuild the Windows
    desktop app, and relaunch it.

.DESCRIPTION
    Flutter refuses to build from paths containing an apostrophe or
    parentheses, so the build copy lives at C:\dev\anubis-build.
    This script mirrors apps\mobile into that copy (keeping build output and
    generated folders), runs flutter pub get + flutter build windows, then
    starts the freshly built exe.

.PARAMETER BuildRoot
    Clean-path build copy. Default: C:\dev\anubis-build

.PARAMETER NoLaunch
    Build only; do not start the app afterwards.

.PARAMETER NoPause
    Do not wait for Enter at the end (for automation).
#>
[CmdletBinding()]
param(
    [string]$BuildRoot = 'C:\dev\anubis-build',
    [switch]$NoLaunch,
    [switch]$NoPause
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

function Write-Step([string]$Message) {
    Write-Host ''
    Write-Host "==> $Message" -ForegroundColor Cyan
}

function Fail([string]$Message) {
    Write-Host ''
    Write-Host "ERROR: $Message" -ForegroundColor Red
    if (-not $NoPause) {
        Read-Host 'Press Enter to close'
    }
    exit 1
}

$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$sourceMobile = Join-Path $repoRoot 'apps\mobile'
$destMobile = Join-Path $BuildRoot 'apps\mobile'
$exePath = Join-Path $destMobile 'build\windows\x64\runner\Debug\AnubisShieldVPN.exe'

if (-not (Test-Path $sourceMobile)) {
    Fail "Source folder not found: $sourceMobile"
}

$flutter = $null
$flutterCommand = Get-Command flutter -ErrorAction SilentlyContinue
if ($null -ne $flutterCommand) {
    $flutter = $flutterCommand.Source
}
elseif (Test-Path 'C:\src\flutter\bin\flutter.bat') {
    $flutter = 'C:\src\flutter\bin\flutter.bat'
}
if ([string]::IsNullOrWhiteSpace($flutter)) {
    Fail 'Flutter executable not found. Add it to PATH or install it at C:\src\flutter.'
}

if (-not (Test-Path $destMobile)) {
    Write-Step "Creating build copy folder: $destMobile"
    New-Item -ItemType Directory -Force -Path $destMobile | Out-Null
}

Write-Step 'Stopping running app (releases the exe file lock)'
$appProcesses = @(Get-Process -Name 'AnubisShieldVPN' -ErrorAction SilentlyContinue)
if ($appProcesses.Count -gt 0) {
    $appProcesses | Stop-Process -Force
    Start-Sleep -Milliseconds 800
    Write-Host "Stopped $($appProcesses.Count) running instance(s)."
}
else {
    Write-Host 'App was not running.'
}

Write-Step "Syncing source to build copy"
Write-Host "  from: $sourceMobile"
Write-Host "  to:   $destMobile"
$robocopyArgs = @(
    $sourceMobile,
    $destMobile,
    '/MIR',
    '/XD', 'build', '.dart_tool', 'ephemeral',
    '/NFL', '/NDL', '/NJH', '/NJS', '/NP'
)
& robocopy @robocopyArgs | Out-Host
$roboExit = $LASTEXITCODE
if ($roboExit -ge 8) {
    Fail "robocopy failed with exit code $roboExit"
}
Write-Host "Sync complete (robocopy exit code $roboExit)."

Push-Location $destMobile
try {
    Write-Step 'Fetching Flutter dependencies'
    & $flutter pub get | Out-Host
    if ($LASTEXITCODE -ne 0) {
        Fail 'flutter pub get failed.'
    }

    Write-Step 'Building Windows app (debug). This can take a few minutes.'
    & $flutter build windows --debug | Out-Host
    if ($LASTEXITCODE -ne 0) {
        Fail 'flutter build windows failed.'
    }
}
finally {
    Pop-Location
}

if (-not $NoLaunch) {
    if (-not (Test-Path $exePath)) {
        Fail "Build succeeded but the executable was not found: $exePath"
    }

    Write-Step 'Checking local backend'
    try {
        Invoke-RestMethod -Uri 'http://127.0.0.1:8000/health/live' -TimeoutSec 2 | Out-Null
        Write-Host 'Backend API is responding on http://127.0.0.1:8000.'
    }
    catch {
        Write-Host 'WARNING: backend API is not responding on http://127.0.0.1:8000.' -ForegroundColor Yellow
        Write-Host '         Start it with scripts\start-local-no-docker.ps1, then log in from the app.' -ForegroundColor Yellow
    }

    Write-Step 'Launching app'
    Start-Process -FilePath $exePath | Out-Null
    Write-Host "Started: $exePath"
}

Write-Host ''
Write-Host 'Done.' -ForegroundColor Green
if (-not $NoPause) {
    Read-Host 'Press Enter to close'
}
