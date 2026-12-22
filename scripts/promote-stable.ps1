#!/usr/bin/env pwsh
# promote-stable.ps1
# Mark the currently deployed image tag as the stable/known-good baseline.
# Run this AFTER a full rollout completes successfully.
#
# Usage:
#   .\scripts\promote-stable.ps1 -ImageTag v1.2.3

param(
    [Parameter(Mandatory = $true)]
    [string]$ImageTag,

    [string]$ApiUrl      = "http://localhost:8000",
    [string]$AdminToken  = $env:ANUBIS_ADMIN_TOKEN
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$repoRoot      = Resolve-Path "$PSScriptRoot\.."
$stableTagFile = Join-Path $repoRoot ".rollout-stable-tag"

function Write-Ok([string]$msg) { Write-Host "  OK $msg" -ForegroundColor Green }
function Write-Warn([string]$msg) { Write-Host "  WARN $msg" -ForegroundColor Yellow }

Write-Host ""
Write-Host "[PROMOTE] Marking $ImageTag as stable baseline ..." -ForegroundColor Cyan

# Save stable tag
Set-Content -Path $stableTagFile -Value $ImageTag -Encoding UTF8
Write-Ok "Saved stable tag to .rollout-stable-tag"

# Optionally log to admin operation log
if (-not [string]::IsNullOrWhiteSpace($AdminToken)) {
    try {
        $body = @{
            action        = "promote_stable"
            resource_type = "deployment"
            resource_id   = $ImageTag
            details       = "Promoted $ImageTag to stable baseline after successful full rollout"
            status        = "success"
        } | ConvertTo-Json
        $headers = @{ Authorization = "Bearer $AdminToken"; "Content-Type" = "application/json" }
        Invoke-RestMethod -Method POST -Uri "$ApiUrl/v1/admin/operation-logs" `
                          -Headers $headers -Body $body -TimeoutSec 10 | Out-Null
        Write-Ok "Admin operation log created"
    } catch {
        Write-Warn "Could not log promotion to admin API: $_"
    }
}

Write-Host ""
Write-Host "  Stable baseline is now: $ImageTag" -ForegroundColor Green
Write-Host "  Rollbacks will target this tag until the next promotion." -ForegroundColor White
Write-Host ""
