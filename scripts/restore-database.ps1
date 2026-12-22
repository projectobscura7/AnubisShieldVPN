param(
    [Parameter(Mandatory = $true)]
    [string]$BackupFile,

    [string[]]$ComposeFiles = @("docker-compose.yml", "docker-compose.staging.yml")
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$dockerDir = Join-Path $repoRoot "infra/docker"

if (-not (Test-Path $BackupFile)) {
    throw "Backup file not found: $BackupFile"
}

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

$sql = Get-Content -Path $BackupFile -Raw -Encoding utf8

Push-Location $dockerDir
try {
    $composeArgs = @()
    foreach ($composeFile in $ComposeFiles) {
        $composeArgs += @("-f", $composeFile)
    }

    $sql | & docker compose @composeArgs exec -T -e "PGPASSWORD=$postgresPassword" postgres psql -v ON_ERROR_STOP=1 -h localhost -U $postgresUser -d $postgresDb
    if ($LASTEXITCODE -ne 0) {
        throw "psql restore failed with exit code $LASTEXITCODE"
    }

    Write-Host "Database restore completed from $BackupFile" -ForegroundColor Green
} finally {
    Pop-Location
}