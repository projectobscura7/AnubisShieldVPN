param(
    [string]$BackupDir = (Join-Path $PSScriptRoot "..\backups"),
    [string[]]$ComposeFiles = @("docker-compose.yml", "docker-compose.staging.yml")
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$dockerDir = Join-Path $repoRoot "infra/docker"

$postgresPassword = [Environment]::GetEnvironmentVariable("ANUBIS_POSTGRES_PASSWORD")
if ([string]::IsNullOrWhiteSpace($postgresPassword)) {
    Write-Host "ANUBIS_POSTGRES_PASSWORD is not set in your shell environment." -ForegroundColor Yellow
    Write-Host "Set it before running, e.g.:" -ForegroundColor Yellow
    Write-Host '$env:ANUBIS_POSTGRES_PASSWORD = "<strong_password>"' -ForegroundColor Yellow
    exit 1
}

$postgresUser = [Environment]::GetEnvironmentVariable("ANUBIS_POSTGRES_USER")
if ([string]::IsNullOrWhiteSpace($postgresUser)) {
    $postgresUser = "anubis"
}

$postgresDb = [Environment]::GetEnvironmentVariable("ANUBIS_POSTGRES_DB")
if ([string]::IsNullOrWhiteSpace($postgresDb)) {
    $postgresDb = "anubis"
}

if (-not (Test-Path $BackupDir)) {
    New-Item -ItemType Directory -Path $BackupDir | Out-Null
}

$timestamp = Get-Date -Format "yyyyMMdd-HHmmss"
$backupFile = Join-Path $BackupDir "anubis-$timestamp.sql"

Push-Location $dockerDir
try {
    $composeArgs = @()
    foreach ($composeFile in $ComposeFiles) {
        $composeArgs += @("-f", $composeFile)
    }

    $dump = & docker compose @composeArgs exec -T -e "PGPASSWORD=$postgresPassword" postgres pg_dump --clean --if-exists --no-owner --no-privileges -h localhost -U $postgresUser -d $postgresDb
    if ($LASTEXITCODE -ne 0) {
        throw "pg_dump failed with exit code $LASTEXITCODE"
    }

    Set-Content -Path $backupFile -Value $dump -Encoding utf8
    Write-Host "Database backup written to $backupFile" -ForegroundColor Green
} finally {
    Pop-Location
}