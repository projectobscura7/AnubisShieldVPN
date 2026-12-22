Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$repoRoot = Resolve-Path "$PSScriptRoot\.."
$dockerDir = Join-Path $repoRoot "infra/docker"
$monitoringEnvFile = Join-Path $dockerDir "env/monitoring.staging.env"

& (Join-Path $repoRoot "scripts/start-staging.ps1")

Push-Location $dockerDir
try {
    if (-not (Test-Path $monitoringEnvFile)) {
        Write-Warning "Monitoring env file not found at infra/docker/env/monitoring.staging.env; alerting integrations may be disabled."
        Write-Host "Create it from infra/docker/env/monitoring.staging.env.example before production-like monitoring runs." -ForegroundColor Yellow
    }

    $composeArgs = @(
        "compose"
        "--env-file"
        "./env/monitoring.staging.env"
        "-f"
        "docker-compose.yml"
        "-f"
        "docker-compose.staging.yml"
        "-f"
        "docker-compose.monitoring.yml"
        "up"
        "-d"
    )

    if (-not (Test-Path $monitoringEnvFile)) {
        $composeArgs = @(
            "compose"
            "-f"
            "docker-compose.yml"
            "-f"
            "docker-compose.staging.yml"
            "-f"
            "docker-compose.monitoring.yml"
            "up"
            "-d"
        )
    }

    docker @composeArgs
    Write-Host "Monitoring baseline started." -ForegroundColor Green
    Write-Host "Prometheus: http://localhost:9090"
    Write-Host "Alertmanager: http://localhost:9093"
    Write-Host "Grafana: http://localhost:3000 (admin/admin)"
} finally {
    Pop-Location
}
