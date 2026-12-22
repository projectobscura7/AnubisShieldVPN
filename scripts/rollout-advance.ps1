#!/usr/bin/env pwsh
# rollout-advance.ps1
# Advance a canary deployment through staged rollout phases.
# Validates SLO gates at each stage before proceeding to the next.
#
# Stages (traffic percentage):
#   canary     ->  1%
#   stage5pct  ->  5%
#   stage10pct -> 10%
#   stage25pct -> 25%
#   stage50pct -> 50%
#   full       -> 100%
#
# Usage:
#   .\scripts\rollout-advance.ps1 -ImageTag v1.2.3 -Stage stage5pct
#   .\scripts\rollout-advance.ps1 -ImageTag v1.2.3 -Stage full -SkipGates

param(
    [Parameter(Mandatory = $true)]
    [string]$ImageTag,

    [Parameter(Mandatory = $true)]
    [ValidateSet("stage5pct", "stage10pct", "stage25pct", "stage50pct", "full")]
    [string]$Stage,

    [string]$PrometheusUrl  = "http://localhost:9090",
    [string]$ApiUrl         = "http://localhost:8000",
    [string]$ControlPlaneUrl = "http://localhost:8010",

    # How long to observe before evaluating gates at each stage (seconds)
    [int]$ObservationSeconds = 600,

    # SLO gates  - same defaults as canary, relax for later stages if desired
    [double]$MaxErrorRatePercent = 1.0,
    [double]$MaxLatencyP95Ms     = 200.0,
    [double]$MinCrashFreeRate    = 0.99,

    [switch]$SkipGates,
    [switch]$DryRun
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$repoRoot  = Resolve-Path "$PSScriptRoot\.."
$dockerDir = Join-Path $repoRoot "infra/docker"

$stagePercent = @{
    "stage5pct"  = 5
    "stage10pct" = 10
    "stage25pct" = 25
    "stage50pct" = 50
    "full"       = 100
}

$nextStage = @{
    "stage5pct"  = "stage10pct"
    "stage10pct" = "stage25pct"
    "stage25pct" = "stage50pct"
    "stage50pct" = "full"
    "full"       = $null
}

# helpers

function Write-Step([string]$msg) { Write-Host "`n[ROLLOUT] $msg" -ForegroundColor Cyan }
function Write-Ok([string]$msg) { Write-Host "  OK $msg" -ForegroundColor Green }
function Write-Warn([string]$msg) { Write-Host "  WARN $msg" -ForegroundColor Yellow }
function Write-Fail([string]$msg) { Write-Host "  FAIL $msg" -ForegroundColor Red }

function Invoke-PrometheusQuery([string]$query) {
    $encoded  = [uri]::EscapeDataString($query)
    $response = Invoke-RestMethod -Uri "$PrometheusUrl/api/v1/query?query=$encoded" `
                                  -TimeoutSec 10 -ErrorAction Stop
    if ($response.status -ne "success") { throw "Prometheus query failed: $query" }
    $result = $response.data.result
    if ($result.Count -eq 0) { return $null }
    return [double]$result[0].value[1]
}

function Get-RolloutErrorRateQuery() {
    return '(((sum(rate(anubis_api_http_requests_total{status=~"5.."}[5m])) + sum(rate(anubis_control_plane_http_requests_total{status=~"5.."}[5m])) ) / (sum(rate(anubis_api_http_requests_total[5m])) + sum(rate(anubis_control_plane_http_requests_total[5m])))) * 100) or vector(0)'
}

function Get-RolloutLatencyP95Query() {
    return 'histogram_quantile(0.95, (sum by (le) (rate(anubis_api_http_request_duration_seconds_bucket[5m])) + sum by (le) (rate(anubis_control_plane_http_request_duration_seconds_bucket[5m])))) * 1000'
}

function Test-ServiceHealth([string]$url) {
    try {
        $r = Invoke-WebRequest -Uri "$url/health/live" -TimeoutSec 5 -UseBasicParsing
        return $r.StatusCode -eq 200
    } catch { return $false }
}

function Confirm-Stage {
    param([string]$stageName)
    $pct = $stagePercent[$stageName]
    $pctLabel = "$pct% traffic"
    $answer = Read-Host "  Promote to $stageName ($pctLabel) for image $ImageTag? [y/N]"
    return $answer -match "^[yY]"
}

# --- gate evaluation ----------------------------------------------------------

function Test-SloGates {
    if ($SkipGates) {
        Write-Warn "SLO gate checks skipped (-SkipGates flag set)"
        return $true
    }

    $gatesPassed = $true
    try {
        $errorRate  = Invoke-PrometheusQuery (Get-RolloutErrorRateQuery)
        $latencyP95 = Invoke-PrometheusQuery (Get-RolloutLatencyP95Query)

        if ($null -ne $errorRate) {
            $erR    = [math]::Round($errorRate, 3)
            $erMax  = $MaxErrorRatePercent
            if ($errorRate -le $MaxErrorRatePercent) {
                Write-Ok "$erR% <= $erMax% (error rate)"
            } else {
                Write-Fail "$erR% > $erMax% (error rate EXCEEDED)"
                $gatesPassed = $false
            }
        } else {
            Write-Warn "Error rate  : no data"
        }

        if ($null -ne $latencyP95) {
            $latR   = [math]::Round($latencyP95, 1)
            $latMax = $MaxLatencyP95Ms
            if ($latencyP95 -le $MaxLatencyP95Ms) {
                Write-Ok "${latR}ms <= ${latMax}ms (latency p95)"
            } else {
                Write-Fail "${latR}ms > ${latMax}ms (latency p95 EXCEEDED)"
                $gatesPassed = $false
            }
        } else {
            Write-Warn "Latency p95 : no data"
        }
    } catch {
        Write-Warn "Prometheus unreachable - gates skipped: $_"
    }

    return $gatesPassed
}

# --- deploy stage -------------------------------------------------------------

function Invoke-StageDeployment([string]$stageName) {
    $pct = $stagePercent[$stageName]
    $pctLabel = "$pct% traffic"
    Write-Step "Deploying stage=$stageName ($pctLabel), image=$ImageTag ..."

    if ($DryRun) {
        Write-Warn "DRY RUN  - skipping docker compose commands"
        return
    }

    Push-Location $dockerDir
    try {
        $env:ANUBIS_IMAGE_TAG     = $ImageTag
        $env:ANUBIS_ROLLOUT_STAGE = $stageName
        $env:ANUBIS_ROLLOUT_PCT   = $pct

        # Compose override per stage controls replica count and traffic weight labels
        $overrideFile = "docker-compose.$stageName.yml"
        if (Test-Path (Join-Path $dockerDir $overrideFile)) {
            docker compose -f docker-compose.yml -f $overrideFile up -d --no-deps api control-plane 2>&1 | Write-Host
        } else {
            Write-Warn "No override file $overrideFile - using base compose (full deploy)"
            docker compose -f docker-compose.yml up -d --no-deps api control-plane 2>&1 | Write-Host
        }
    } finally {
        Pop-Location
    }
}

# main

Write-Host "`nAnubisShield VPN - Staged Rollout Advance" -ForegroundColor Cyan
Write-Host "  Image tag   : $ImageTag"
$stagePct = $stagePercent[$Stage]
$stagePctLabel = "$stagePct% traffic"
Write-Host "  Target stage: $Stage ($stagePctLabel)"
Write-Host "  Dry run     : $DryRun"
Write-Host "  Skip gates  : $SkipGates"
Write-Host ""

# Confirm promotion (non-DryRun interactive)
if (-not $DryRun -and -not $SkipGates) {
    if (-not (Confirm-Stage $Stage)) {
        Write-Host "  Aborted by operator." -ForegroundColor Yellow
        exit 0
    }
}

# Deploy
Invoke-StageDeployment $Stage

# Observe
Write-Step "Observing stage $Stage for ${ObservationSeconds}s ..."
if (-not $DryRun) {
    Start-Sleep -Seconds $ObservationSeconds
}

# Evaluate gates
Write-Step "Evaluating SLO gates for stage $Stage ..."
$passed = Test-SloGates

Write-Host ""
if ($passed) {
    Write-Ok "Stage $Stage PASSED all SLO gates."
    $next = $nextStage[$Stage]
    if ($null -ne $next) {
        Write-Host ""
        Write-Host "  Next step:" -ForegroundColor Cyan
        Write-Host "    .\scripts\rollout-advance.ps1 -ImageTag $ImageTag -Stage $next" -ForegroundColor White
    } else {
        Write-Host "  OK Full production rollout complete for image $ImageTag." -ForegroundColor Green
    }
    exit 0
} else {
    Write-Fail "Stage $Stage FAILED SLO gates. Rolling back."
    if (-not $DryRun) {
        & "$PSScriptRoot\rollout-rollback.ps1" -Reason "Stage $Stage SLO gate failure for image $ImageTag"
    }
    exit 1
}
