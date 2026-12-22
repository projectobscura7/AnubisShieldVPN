Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$repoRoot = Resolve-Path "$PSScriptRoot\.."
$dockerDir = Join-Path $repoRoot "infra/docker"
$envDir = Join-Path $dockerDir "env"

$apiEnv = Join-Path $envDir "api.staging.env"
$cpEnv = Join-Path $envDir "control-plane.staging.env"
$apiExample = Join-Path $envDir "api.staging.env.example"
$cpExample = Join-Path $envDir "control-plane.staging.env.example"

if (-not (Test-Path $apiEnv) -or -not (Test-Path $cpEnv)) {
    Write-Host "Missing staging env files." -ForegroundColor Yellow
    Write-Host "Create these files before starting staging:" -ForegroundColor Yellow
    Write-Host "- $apiEnv" -ForegroundColor Yellow
    Write-Host "- $cpEnv" -ForegroundColor Yellow
    Write-Host "You can copy from:" -ForegroundColor Yellow
    Write-Host "- $apiExample" -ForegroundColor Yellow
    Write-Host "- $cpExample" -ForegroundColor Yellow
    exit 1
}

$postgresPassword = [Environment]::GetEnvironmentVariable("ANUBIS_POSTGRES_PASSWORD")
if ([string]::IsNullOrWhiteSpace($postgresPassword)) {
    Write-Host "ANUBIS_POSTGRES_PASSWORD is not set in your shell environment." -ForegroundColor Yellow
    Write-Host "Set it before running, e.g.:" -ForegroundColor Yellow
    Write-Host '$env:ANUBIS_POSTGRES_PASSWORD = "<strong_password>"' -ForegroundColor Yellow
    exit 1
}

Push-Location $dockerDir
try {
    docker compose -f docker-compose.yml -f docker-compose.staging.yml up --build -d
    Write-Host "Staging baseline started." -ForegroundColor Green
    Write-Host "API: http://localhost:8000/health/live"
    Write-Host "Control Plane: http://localhost:8010/health/live"
} finally {
    Pop-Location
}
