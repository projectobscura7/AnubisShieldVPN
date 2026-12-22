param(
    [string]$ApiBaseUrl = "http://127.0.0.1:8000",
    [string]$ControlPlaneBaseUrl = "http://127.0.0.1:8010",
    [int]$StressIterations = 100,
    [switch]$SkipMobile
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$repoRoot = Resolve-Path "$PSScriptRoot\.."
$pythonExe = Join-Path $repoRoot ".venv\Scripts\python.exe"
$apiDir = Join-Path $repoRoot "backend/api"
$controlPlaneDir = Join-Path $repoRoot "backend/control-plane"
$mobileDir = Join-Path $repoRoot "apps/mobile"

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

if (-not (Test-Path $pythonExe)) {
    throw "Python virtual environment not found at $pythonExe"
}

Write-Host "Running backend API tests..."
Push-Location $apiDir
try {
    & $pythonExe -m pytest tests/test_routes.py tests/test_security_config.py
} finally {
    Pop-Location
}

Write-Host "Running control-plane tests..."
Push-Location $controlPlaneDir
try {
    & $pythonExe -m pytest tests/test_routes.py
} finally {
    Pop-Location
}

if (-not $SkipMobile) {
    $flutterBin = Resolve-FlutterBinary

    Write-Host "Running mobile analyze and tests..."
    Push-Location $mobileDir
    try {
        & $flutterBin pub get
        & $flutterBin analyze
        & $flutterBin test
    } finally {
        Pop-Location
    }
}

$apiHealth = "$ApiBaseUrl/health/live"
$controlHealth = "$ControlPlaneBaseUrl/health/live"
$apiFailures = 0
$controlFailures = 0

Write-Host "Running connectivity stress checks ($StressIterations iterations)..."
for ($i = 1; $i -le $StressIterations; $i++) {
    try {
        Invoke-RestMethod $apiHealth | Out-Null
    } catch {
        $apiFailures++
    }

    try {
        Invoke-RestMethod $controlHealth | Out-Null
    } catch {
        $controlFailures++
    }
}

$apiSuccessRate = [Math]::Round((($StressIterations - $apiFailures) / [double]$StressIterations) * 100, 2)
$controlSuccessRate = [Math]::Round((($StressIterations - $controlFailures) / [double]$StressIterations) * 100, 2)

Write-Host "QA baseline summary"
Write-Host "- API health success rate: $apiSuccessRate%"
Write-Host "- Control-plane health success rate: $controlSuccessRate%"
Write-Host "- API failures: $apiFailures / $StressIterations"
Write-Host "- Control-plane failures: $controlFailures / $StressIterations"

if ($apiSuccessRate -lt 95 -or $controlSuccessRate -lt 95) {
    throw "Connectivity stress baseline failed: success rate below 95%."
}

Write-Host "QA baseline checks completed successfully." -ForegroundColor Green
