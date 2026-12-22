param(
    [int]$ApiPort = 8000,
    [int]$ControlPlanePort = 8010,
    [switch]$Force
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$repoRoot = Resolve-Path "$PSScriptRoot\.."
$pidFile = Join-Path $repoRoot ".runtime\local-services.pids.json"

function Stop-ProcessIfRunning {
    param(
        [Parameter(Mandatory = $true)][int]$ProcessId,
        [switch]$ForceKill
    )

    $process = Get-Process -Id $ProcessId -ErrorAction SilentlyContinue
    if ($null -eq $process) {
        return $false
    }

    Stop-Process -Id $ProcessId -Force:$ForceKill
    return $true
}

function Stop-PortProcess {
    param(
        [Parameter(Mandatory = $true)][int]$Port,
        [switch]$ForceKill
    )

    $connection = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue |
        Select-Object -First 1
    if ($null -eq $connection) {
        return $false
    }

    $processId = [int]$connection.OwningProcess
    $process = Get-Process -Id $processId -ErrorAction SilentlyContinue
    if ($null -eq $process) {
        return $false
    }

    Stop-Process -Id $processId -Force:$ForceKill
    Write-Host "Stopped PID $processId listening on port $Port"
    return $true
}

$stoppedAny = $false

if (Test-Path $pidFile) {
    $data = $null
    try {
        $data = Get-Content $pidFile -Raw | ConvertFrom-Json
    }
    catch {
        Write-Warning "Failed to parse PID file at $pidFile. Continuing with port-based fallback."
    }

    if ($null -ne $data) {
        foreach ($name in @("control_plane_pid", "api_pid", "control_plane_shell_pid", "api_shell_pid")) {
            $property = $data.PSObject.Properties[$name]
            if ($null -eq $property) {
                continue
            }

            $pidValue = $property.Value
            if ($pidValue -is [int] -and $pidValue -gt 0) {
                try {
                    if (Stop-ProcessIfRunning -ProcessId $pidValue -ForceKill:$Force) {
                        Write-Host "Stopped $name PID $pidValue"
                        $stoppedAny = $true
                    }
                }
                catch {
                    Write-Warning "Failed to stop $name PID $pidValue from PID file."
                }
            }
        }
    }
}

if (-not $stoppedAny) {
    Write-Host "No tracked process stopped from PID file. Trying port-based fallback..."
}

if (Stop-PortProcess -Port $ControlPlanePort -ForceKill:$Force) {
    $stoppedAny = $true
}
if (Stop-PortProcess -Port $ApiPort -ForceKill:$Force) {
    $stoppedAny = $true
}

if (Test-Path $pidFile) {
    Remove-Item $pidFile -Force
}

if ($stoppedAny) {
    Write-Host "Local backend services stopped."
}
else {
    Write-Host "No local backend service processes were found to stop."
}