param(
    [string]$BindAddress = "127.0.0.1",
    [int]$ApiPort = 8000,
    [int]$ControlPlanePort = 8010,
    [string]$PythonPath = "",
    [switch]$ForceStop,
    [switch]$DryRun
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$repoRoot = Resolve-Path "$PSScriptRoot\.."
$stopScript = Join-Path $repoRoot "scripts\stop-local-no-docker.ps1"
$startScript = Join-Path $repoRoot "scripts\start-local-no-docker.ps1"

if (-not (Test-Path $stopScript)) {
    throw "Missing script: $stopScript"
}
if (-not (Test-Path $startScript)) {
    throw "Missing script: $startScript"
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

$stopParams = @{
    ApiPort = $ApiPort
    ControlPlanePort = $ControlPlanePort
}
if ($ForceStop) {
    $stopParams.Force = $true
}

$startParams = @{
    BindAddress = $BindAddress
    ApiPort = $ApiPort
    ControlPlanePort = $ControlPlanePort
}
if (-not [string]::IsNullOrWhiteSpace($PythonPath)) {
    $startParams.PythonPath = $PythonPath
}

if ($DryRun) {
    $stopPreview = $stopParams.GetEnumerator() | ForEach-Object { "-$($_.Key) $($_.Value)" }
    $startPreview = $startParams.GetEnumerator() | ForEach-Object { "-$($_.Key) $($_.Value)" }
    Write-Host "[DRY RUN] Would stop: $stopScript $($stopPreview -join ' ')"
    Write-Host "[DRY RUN] Would start: $startScript $($startPreview -join ' ')"
    Write-Host "[DRY RUN] Would health-check: $controlPlaneHealthUrl"
    Write-Host "[DRY RUN] Would health-check: $apiHealthUrl"
    exit 0
}

Write-Host "Stopping local services..."
& $stopScript @stopParams

Write-Host "Starting local services..."
& $startScript @startParams

$maxChecks = 15
$healthy = $false
for ($i = 0; $i -lt $maxChecks; $i++) {
    $cpHealthy = Test-HealthEndpoint -Url $controlPlaneHealthUrl
    $apiHealthy = Test-HealthEndpoint -Url $apiHealthUrl
    if ($cpHealthy -and $apiHealthy) {
        $healthy = $true
        break
    }
    Start-Sleep -Seconds 1
}

if (-not $healthy) {
    throw "Services did not become healthy in time. Check backend terminal windows."
}

Write-Host "Restart complete."
Write-Host "  $controlPlaneHealthUrl"
Write-Host "  $apiHealthUrl"