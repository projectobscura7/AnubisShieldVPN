param(
    [string]$DeviceId = "",
    [string]$ApiBaseUrl = "http://127.0.0.1:8000",
    [string]$ApiCertSha256Pins = "",
    [string]$BindAddress = "127.0.0.1",
    [int]$ApiPort = 8000,
    [int]$ControlPlanePort = 8010,
    [string]$PythonPath = "",
    [switch]$SkipBackendStart,
    [switch]$NoAdbReverse,
    [switch]$Release,
    [switch]$DryRun
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$repoRoot = Resolve-Path "$PSScriptRoot\.."
$mobileDir = Join-Path $repoRoot "apps\mobile"
$startScript = Join-Path $repoRoot "scripts\start-local-no-docker.ps1"

if (-not (Test-Path $mobileDir)) {
    throw "Mobile directory not found: $mobileDir"
}
if (-not (Test-Path $startScript)) {
    throw "Missing script: $startScript"
}

function Resolve-FlutterBinary {
    $flutterCommand = Get-Command flutter -ErrorAction SilentlyContinue
    if ($null -ne $flutterCommand -and -not [string]::IsNullOrWhiteSpace($flutterCommand.Source)) {
        return $flutterCommand.Source
    }

    $candidates = @(
        "C:\src\flutter\bin\flutter.bat",
        (Join-Path $env:USERPROFILE "flutter\bin\flutter.bat"),
        (Join-Path $env:USERPROFILE "development\flutter\bin\flutter.bat"),
        (Join-Path $env:LOCALAPPDATA "flutter\bin\flutter.bat")
    )

    foreach ($candidate in $candidates) {
        if (Test-Path $candidate) {
            return $candidate
        }
    }

    throw "Flutter executable not found. Add flutter to PATH or install Flutter in a common location."
}

function Resolve-PlatformTools {
    $sdkRoots = @(
        $env:ANDROID_SDK_ROOT,
        $env:ANDROID_HOME,
        (Join-Path $env:LOCALAPPDATA "Android\Sdk")
    )

    foreach ($root in $sdkRoots) {
        if ([string]::IsNullOrWhiteSpace($root)) {
            continue
        }

        $toolsPath = Join-Path $root "platform-tools"
        $adbPath = Join-Path $toolsPath "adb.exe"
        if (Test-Path $adbPath) {
            return $toolsPath
        }
    }

    throw "adb not found. Install Android platform-tools and set ANDROID_SDK_ROOT or ANDROID_HOME."
}

function Test-HealthEndpoint {
    param([Parameter(Mandatory = $true)][string]$Url)

    try {
        $response = Invoke-WebRequest -UseBasicParsing -Uri $Url -TimeoutSec 2
        return $response.StatusCode -eq 200
    }
    catch {
        return $false
    }
}

function Get-ConnectedAndroidDevices {
    param([Parameter(Mandatory = $true)][string]$AdbExe)

    $lines = & $AdbExe devices | Select-Object -Skip 1
    $connected = @()
    foreach ($line in $lines) {
        $trimmed = $line.Trim()
        if ([string]::IsNullOrWhiteSpace($trimmed)) {
            continue
        }
        if ($trimmed -match "\tdevice$") {
            $connected += ($trimmed -split "\s+")[0]
        }
    }
    return $connected
}

$flutterBin = Resolve-FlutterBinary
$platformTools = Resolve-PlatformTools
$adbExe = Join-Path $platformTools "adb.exe"

$env:ANDROID_SDK_ROOT = Join-Path $env:LOCALAPPDATA "Android\Sdk"
$env:ANDROID_HOME = $env:ANDROID_SDK_ROOT
$env:Path = "C:\src\flutter\bin;$platformTools;" + $env:Path

$controlPlaneHealthUrl = "http://${BindAddress}:$ControlPlanePort/health/live"
$apiHealthUrl = "http://${BindAddress}:$ApiPort/health/live"

Write-Host "Control-plane health: $controlPlaneHealthUrl"
Write-Host "API health: $apiHealthUrl"
Write-Host "Mobile API base URL: $ApiBaseUrl"

$cpHealthy = Test-HealthEndpoint -Url $controlPlaneHealthUrl
$apiHealthy = Test-HealthEndpoint -Url $apiHealthUrl

if (-not $SkipBackendStart -and (-not $cpHealthy -or -not $apiHealthy)) {
    $startArgs = @(
        "-BindAddress", $BindAddress,
        "-ApiPort", $ApiPort,
        "-ControlPlanePort", $ControlPlanePort
    )

    if (-not [string]::IsNullOrWhiteSpace($PythonPath)) {
        $startArgs += @("-PythonPath", $PythonPath)
    }

    if ($DryRun) {
        Write-Host "[DRY RUN] Would start backend services: $startScript $($startArgs -join ' ')"
    }
    else {
        Write-Host "Starting local backend services (no Docker)..."
        & $startScript @startArgs
    }
}
elseif (-not $SkipBackendStart) {
    Write-Host "Local backend services already responding."
}

$devices = @(Get-ConnectedAndroidDevices -AdbExe $adbExe)
if ($DeviceId -eq "") {
    if ($devices.Count -eq 0) {
        throw "No Android device detected by adb. Connect a phone/emulator and enable debugging."
    }
    if ($devices.Count -gt 1) {
        throw "Multiple devices connected: $($devices -join ', '). Pass -DeviceId explicitly."
    }
    $DeviceId = $devices[0]
}

if ($devices -notcontains $DeviceId) {
    throw "Device '$DeviceId' is not in connected adb devices: $($devices -join ', ')"
}

if ($DryRun) {
    Write-Host "[DRY RUN] Would clear any stale Android wait-for-debugger setting"
}
else {
    Write-Host "Clearing any stale Android wait-for-debugger setting..."
    & $adbExe -s $DeviceId shell am clear-debug-app | Out-Null
    # Some OEM builds (including MIUI variants) can also persist global debugger flags.
    & $adbExe -s $DeviceId shell settings delete global debug_app | Out-Null
    & $adbExe -s $DeviceId shell settings put global wait_for_debugger 0 | Out-Null
}

$uri = [Uri]$ApiBaseUrl
$isLocalHost = $uri.Host -in @("127.0.0.1", "localhost")
if (-not $NoAdbReverse -and $isLocalHost) {
    $apiPort = if ($uri.IsDefaultPort) { if ($uri.Scheme -eq "https") { 443 } else { 80 } } else { $uri.Port }
    if ($DryRun) {
        Write-Host "[DRY RUN] Would configure adb reverse: tcp:$apiPort -> tcp:$apiPort"
    }
    else {
        Write-Host "Configuring adb reverse: tcp:$apiPort -> tcp:$apiPort"
        & $adbExe -s $DeviceId reverse "tcp:$apiPort" "tcp:$apiPort"
    }
}

$flutterArgs = @(
    "run",
    "-d", $DeviceId,
    "--dart-define=API_BASE_URL=$ApiBaseUrl"
)

if ($Release) {
    $flutterArgs += "--release"
}

if (-not [string]::IsNullOrWhiteSpace($ApiCertSha256Pins)) {
    $flutterArgs += "--dart-define=API_CERT_SHA256_PINS=$ApiCertSha256Pins"
}

if ($DryRun) {
    Write-Host "[DRY RUN] Would run: $flutterBin $($flutterArgs -join ' ')"
    exit 0
}

Push-Location $mobileDir
try {
    & $flutterBin @flutterArgs
}
finally {
    Pop-Location
}
