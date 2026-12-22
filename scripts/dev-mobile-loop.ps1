param(
    [string]$DeviceId = "",
    [string]$ApiBaseUrl = "http://127.0.0.1:8000",
    [string]$BindAddress = "127.0.0.1",
    [int]$ApiPort = 8000,
    [int]$ControlPlanePort = 8010,
    [string]$PythonPath = "",
    [switch]$SkipBackendStart,
    [switch]$SkipBuild,
    [switch]$DryRun
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$repoRoot = Resolve-Path "$PSScriptRoot\.."
$startScript = Join-Path $repoRoot "scripts\start-local-no-docker.ps1"
$deployScript = Join-Path $repoRoot "scripts\deploy-mobile.ps1"

if (-not (Test-Path $startScript)) {
    throw "Missing script: $startScript"
}
if (-not (Test-Path $deployScript)) {
    throw "Missing script: $deployScript"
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

$controlPlaneHealthUrl = "http://${BindAddress}:$ControlPlanePort/health/live"
$apiHealthUrl = "http://${BindAddress}:$ApiPort/health/live"

Write-Host "Control-plane health: $controlPlaneHealthUrl"
Write-Host "API health: $apiHealthUrl"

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

$deployParams = @{
    ApiBaseUrl = $ApiBaseUrl
}

if (-not [string]::IsNullOrWhiteSpace($DeviceId)) {
    $deployParams.DeviceId = $DeviceId
}
if ($SkipBuild) {
    $deployParams.SkipBuild = $true
}

if ($DryRun) {
    $preview = $deployParams.GetEnumerator() | ForEach-Object { "-$($_.Key) $($_.Value)" }
    Write-Host "[DRY RUN] Would deploy mobile app: $deployScript $($preview -join ' ')"
    exit 0
}

& $deployScript @deployParams