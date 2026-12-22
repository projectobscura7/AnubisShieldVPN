#!/usr/bin/env pwsh
# rollout-rollback.ps1
# Emergency or automated rollback to the last known-good image tag.
# Records a rollback incident and restarts services from the stable tag.
#
# Usage:
#   .\scripts\rollout-rollback.ps1
#   .\scripts\rollout-rollback.ps1 -StableTag v1.2.2 -Reason "Latency spike in canary"
#   .\scripts\rollout-rollback.ps1 -DryRun

param(
    # Override the stable tag to roll back to (defaults to last recorded stable)
    [string]$StableTag = "",

    # Human-readable reason (logged to incident tracker)
    [string]$Reason = "Manual rollback",

    [string]$ApiUrl         = "http://localhost:8000",
    [string]$ControlPlaneUrl = "http://localhost:8010",

    # Optional: create an admin incident via API
    [string]$AdminToken = $env:ANUBIS_ADMIN_TOKEN,

    [switch]$DryRun
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$repoRoot       = Resolve-Path "$PSScriptRoot\.."
$dockerDir      = Join-Path $repoRoot "infra/docker"
$stableTagFile  = Join-Path $repoRoot ".rollout-stable-tag"

# helpers

function Write-Step([string]$msg) { Write-Host "`n[ROLLBACK] $msg" -ForegroundColor Yellow }
function Write-Ok([string]$msg) { Write-Host "  OK $msg" -ForegroundColor Green }
function Write-Warn([string]$msg) { Write-Host "  WARN $msg" -ForegroundColor Yellow }
function Write-Fail([string]$msg) { Write-Host "  FAIL $msg" -ForegroundColor Red }

function Get-StableTag {
    if (-not [string]::IsNullOrWhiteSpace($StableTag)) {
        return $StableTag
    }
    if (Test-Path $stableTagFile) {
        return (Get-Content $stableTagFile -Raw).Trim()
    }
    throw "No stable tag found. Provide -StableTag or ensure .rollout-stable-tag exists."
}

function Save-StableTag([string]$tag) {
    Set-Content -Path $stableTagFile -Value $tag -Encoding UTF8
}

function New-AdminIncident([string]$title, [string]$description) {
    if ([string]::IsNullOrWhiteSpace($AdminToken)) {
        Write-Warn "ANUBIS_ADMIN_TOKEN not set - skipping automatic incident creation"
        return
    }

    try {
        $encodedTitle = [System.Web.HttpUtility]::UrlEncode($title)
        $encodedDesc  = [System.Web.HttpUtility]::UrlEncode($description)
        $uri = "$ApiUrl/v1/admin/incidents?title=$encodedTitle&description=$encodedDesc&severity=critical&affected_service=api,control-plane"

        $headers = @{ Authorization = "Bearer $AdminToken" }
        Invoke-RestMethod -Method POST -Uri $uri `
                          -Headers $headers -TimeoutSec 10 | Out-Null
        Write-Ok "Admin incident created: $title"
    } catch {
        Write-Warn "Could not create admin incident: $_"
    }
}

function Test-ServiceHealth([string]$url) {
    try {
        $r = Invoke-WebRequest -Uri "$url/health/live" -TimeoutSec 5 -UseBasicParsing
        return $r.StatusCode -eq 200
    } catch { return $false }
}

# main

Write-Host "`nAnubisShield VPN - ROLLBACK" -ForegroundColor Red
Write-Host "  Reason  : $Reason"
Write-Host "  Dry run : $DryRun"
Write-Host ""

# 1. Resolve stable tag
$resolved = Get-StableTag
Write-Step "Rolling back to stable tag: $resolved"

# 2. Create incident
New-AdminIncident `
    -title "Automatic rollback triggered: $Reason" `
    -description "Rollout to a new image was aborted. Rolling back to $resolved. Reason: $Reason"

# 3. Re-deploy stable image
if ($DryRun) {
    Write-Warn "DRY RUN - skipping docker compose commands"
} else {
    Push-Location $dockerDir
    try {
        $env:ANUBIS_IMAGE_TAG = $resolved
        docker compose -f docker-compose.yml up -d --no-deps api control-plane 2>&1 | Write-Host
    } finally {
        Pop-Location
    }
}

# 4. Verify health after rollback
Write-Step "Verifying services after rollback ..."
$maxWaitSecs = 120
$deadline    = (Get-Date).AddSeconds($maxWaitSecs)
$apiOk       = $false
$cpOk        = $false

if ($DryRun) {
    $apiOk = $true
    $cpOk  = $true
} else {
    while ((Get-Date) -lt $deadline -and (-not $apiOk -or -not $cpOk)) {
        $apiOk = Test-ServiceHealth $ApiUrl
        $cpOk  = Test-ServiceHealth $ControlPlaneUrl
        if (-not $apiOk -or -not $cpOk) { Start-Sleep -Seconds 5 }
    }
}

Write-Host ""
if ($apiOk -and $cpOk) {
    Write-Ok "Both services healthy after rollback to $resolved."
    Write-Host ""
    Write-Host "  Next steps:" -ForegroundColor Cyan
    Write-Host "    1. Investigate root cause for: $Reason" -ForegroundColor White
    Write-Host "    2. Update OPERATIONAL_RUNBOOKS.md with post-mortem findings" -ForegroundColor White
    Write-Host "    3. Re-deploy when fixed: .\scripts\rollout-canary.ps1 -ImageTag <new-tag>" -ForegroundColor White
    exit 0
} else {
    Write-Fail "Services NOT healthy after rollback. Manual intervention required."
    Write-Host ""
    Write-Host "  Emergency steps:" -ForegroundColor Red
    Write-Host "    docker compose -f infra/docker/docker-compose.yml ps" -ForegroundColor White
    Write-Host "    docker compose -f infra/docker/docker-compose.yml logs api" -ForegroundColor White
    Write-Host "    docker compose -f infra/docker/docker-compose.yml logs control-plane" -ForegroundColor White
    exit 1
}
