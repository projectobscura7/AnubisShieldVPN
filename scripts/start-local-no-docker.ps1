param(
    [string]$BindAddress = "127.0.0.1",
    [int]$ApiPort = 8000,
    [int]$ControlPlanePort = 8010,
    [string]$PythonPath = "",
    [switch]$DryRun
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$repoRoot = Resolve-Path "$PSScriptRoot\.."
$apiDir = Join-Path $repoRoot "backend\api"
$controlPlaneDir = Join-Path $repoRoot "backend\control-plane"
$runtimeDir = Join-Path $repoRoot ".runtime"
$pidFile = Join-Path $runtimeDir "local-services.pids.json"

function Get-ListeningPid {
    param(
        [Parameter(Mandatory = $true)][int]$Port,
        [int]$TimeoutSeconds = 10
    )

    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    while ((Get-Date) -lt $deadline) {
        $connection = Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue |
            Select-Object -First 1
        if ($null -ne $connection) {
            return [int]$connection.OwningProcess
        }
        Start-Sleep -Milliseconds 200
    }

    return $null
}

if ([string]::IsNullOrWhiteSpace($PythonPath)) {
    $preferredPython = Join-Path $repoRoot ".venv\Scripts\python.exe"
    $legacyPython = Join-Path $repoRoot ".venv312\Scripts\python.exe"

    if (Test-Path $preferredPython) {
        $PythonPath = $preferredPython
    }
    else {
        $PythonPath = $legacyPython
    }
}

if (-not (Test-Path $PythonPath)) {
    throw "Python executable not found at $PythonPath"
}

$controlPlaneUrl = "http://${BindAddress}:$ControlPlanePort"
$apiBaseUrl = "http://${BindAddress}:$ApiPort"

$controlPlaneArgs = @("-m", "uvicorn", "app.main:app", "--host", $BindAddress, "--port", $ControlPlanePort)
$apiArgs = @("-m", "uvicorn", "app.main:app", "--host", $BindAddress, "--port", $ApiPort)

Write-Host "Starting control-plane: $BindAddress`:$ControlPlanePort"
Write-Host "Starting api: ${BindAddress}:$ApiPort (control-plane: $controlPlaneUrl)"

if ($DryRun) {
    Write-Host "[DRY RUN] control-plane: $PythonPath $($controlPlaneArgs -join ' ')"
    Write-Host "[DRY RUN] api: ANUBIS_API_CONTROL_PLANE_URL=$controlPlaneUrl ; $PythonPath $($apiArgs -join ' ')"
    exit 0
}

$cpProcess = Start-Process -FilePath $PythonPath `
    -ArgumentList $controlPlaneArgs `
    -WorkingDirectory $controlPlaneDir `
    -PassThru

$previousControlPlaneUrl = $env:ANUBIS_API_CONTROL_PLANE_URL
$env:ANUBIS_API_CONTROL_PLANE_URL = $controlPlaneUrl
$apiProcess = Start-Process -FilePath $PythonPath `
    -ArgumentList $apiArgs `
    -WorkingDirectory $apiDir `
    -PassThru
if ($null -eq $previousControlPlaneUrl) {
    Remove-Item Env:ANUBIS_API_CONTROL_PLANE_URL -ErrorAction SilentlyContinue
}
else {
    $env:ANUBIS_API_CONTROL_PLANE_URL = $previousControlPlaneUrl
}

if (-not (Test-Path $runtimeDir)) {
    New-Item -ItemType Directory -Path $runtimeDir | Out-Null
}

$controlPlaneListenerPid = Get-ListeningPid -Port $ControlPlanePort
$apiListenerPid = Get-ListeningPid -Port $ApiPort

$pidPayload = [ordered]@{
    created_at = (Get-Date).ToString("o")
    bind_address = $BindAddress
    api_port = $ApiPort
    control_plane_port = $ControlPlanePort
    api_launcher_pid = $apiProcess.Id
    control_plane_launcher_pid = $cpProcess.Id
    api_pid = $apiListenerPid
    control_plane_pid = $controlPlaneListenerPid
}

$pidPayload | ConvertTo-Json | Set-Content -Encoding UTF8 $pidFile

Write-Host "Control-plane PID: $($cpProcess.Id)"
Write-Host "API PID: $($apiProcess.Id)"
Write-Host "PID file: $pidFile"
Write-Host "Health checks:"
Write-Host "  $controlPlaneUrl/health/live"
Write-Host "  $apiBaseUrl/health/live"
Write-Host "  $apiBaseUrl/health/ready"