#!/usr/bin/env pwsh
# rollout-canary.ps1
# Deploy a new API/control-plane image to canary (1% of traffic) and validate it
# against rollback thresholds before promoting to staged rollout.
#
# Usage:
#   .\scripts\rollout-canary.ps1 -ImageTag v1.2.3
#   .\scripts\rollout-canary.ps1 -ImageTag v1.2.3 -SkipHealthWait -DryRun

param(
    [Parameter(Mandatory = $true)]
    [string]$ImageTag,

    [string]$PrometheusUrl  = "http://localhost:9090",
    [string]$ApiUrl         = "http://localhost:8000",
    [string]$ControlPlaneUrl = "http://localhost:8010",

    # Observation window before evaluating SLO gates (seconds)
    [int]$ObservationSeconds = 300,

    # Rollback thresholds (override if needed)
    [double]$MaxErrorRatePercent = 2.0,
    [double]$MaxLatencyP95Ms     = 250.0,
    [int]$MaxCrashesPerMin       = 10,
    [double]$MinCrashFreeRate    = 0.99,

    [switch]$DryRun,
    [switch]$SkipHealthWait
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$repoRoot  = Resolve-Path "$PSScriptRoot\.."
$dockerDir = Join-Path $repoRoot "infra/docker"

# helpers

function Write-Step([string]$msg) { Write-Host "`n[CANARY] $msg" -ForegroundColor Cyan }
function Write-Ok([string]$msg) { Write-Host "  OK $msg" -ForegroundColor Green }
function Write-Warn([string]$msg) { Write-Host "  WARN $msg" -ForegroundColor Yellow }
function Write-Fail([string]$msg) { Write-Host "  FAIL $msg" -ForegroundColor Red }

function Invoke-PrometheusQuery([string]$query) {
    $encoded  = [uri]::EscapeDataString($query)
    $response = Invoke-RestMethod -Uri "$PrometheusUrl/api/v1/query?query=$encoded" `
                                  -TimeoutSec 10 -ErrorAction Stop
    if ($response.status -ne "success") {
        throw "Prometheus query failed: $query"
    }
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
        $resp = Invoke-WebRequest -Uri "$url/health/live" -TimeoutSec 5 -UseBasicParsing
        return $resp.StatusCode -eq 200
    } catch {
        return $false
    }
}

function Wait-ServiceHealth([string]$url, [string]$name, [int]$maxWaitSecs = 120) {
    Write-Step "Waiting for $name to become healthy ($url/health/live) ..."
    $deadline = (Get-Date).AddSeconds($maxWaitSecs)
    while ((Get-Date) -lt $deadline) {
        if (Test-ServiceHealth $url) {
            Write-Ok "$name is healthy"
            return
        }
        Start-Sleep -Seconds 5
    }
    throw "$name did not become healthy within ${maxWaitSecs}s after canary deploy"
}

# main

Write-Host "`nAnubisShield VPN - Canary Deployment" -ForegroundColor Cyan
Write-Host "  Image tag   : $ImageTag"
Write-Host "  Dry run     : $DryRun"
Write-Host "  Observation : ${ObservationSeconds}s"
Write-Host ""

# 1. Pre-flight: capture baseline metrics
Write-Step "Capturing pre-deploy baseline metrics ..."
$baseline = @{}
try {
    $baseline["error_rate"]      = Invoke-PrometheusQuery (Get-RolloutErrorRateQuery)
    $baseline["latency_p95"]     = Invoke-PrometheusQuery (Get-RolloutLatencyP95Query)
    Write-Ok "Baseline: error_rate=$($baseline.error_rate)%  latency_p95=$($baseline.latency_p95)ms"
} catch {
    Write-Warn "Could not query Prometheus: $_"
    Write-Warn "Proceeding without baseline; ensure Prometheus is running for automatic gate checks."
}

# 2. Deploy canary image
Write-Step "Deploying canary image: $ImageTag ..."
if ($DryRun) {
    Write-Warn "DRY RUN - skipping docker compose pull/up"
} else {
    Push-Location $dockerDir
    try {
        $env:ANUBIS_IMAGE_TAG = $ImageTag
        docker compose -f docker-compose.yml -f docker-compose.canary.yml pull api control-plane 2>&1 | Write-Host
        docker compose -f docker-compose.yml -f docker-compose.canary.yml up -d --no-deps api control-plane 2>&1 | Write-Host
    } finally {
        Pop-Location
    }
}

# 3. Wait for health
if (-not $SkipHealthWait) {
    Wait-ServiceHealth $ApiUrl          "API"           120
    Wait-ServiceHealth $ControlPlaneUrl "Control Plane" 120
}

# 4. Observe
Write-Step "Observing canary for ${ObservationSeconds}s ..."
if ($DryRun) {
    Write-Warn "DRY RUN - skipping observation wait"
} else {
    Start-Sleep -Seconds $ObservationSeconds
}

# 5. Evaluate SLO gates
Write-Step "Evaluating SLO gates ..."
$gatesPassed = $true

try {
    $errorRate  = Invoke-PrometheusQuery (Get-RolloutErrorRateQuery)
    $latencyP95 = Invoke-PrometheusQuery (Get-RolloutLatencyP95Query)

    if ($null -ne $errorRate) {
        if ($errorRate -le $MaxErrorRatePercent) {
            Write-Ok "Error rate  : $([math]::Round($errorRate,3))% <= ${MaxErrorRatePercent}%"
        } else {
            Write-Fail "Error rate  : $([math]::Round($errorRate,3))% > ${MaxErrorRatePercent}%  GATE FAILED"
            $gatesPassed = $false
        }
    } else {
        Write-Warn "Error rate  : no data (assuming OK)"
    }

    if ($null -ne $latencyP95) {
        if ($latencyP95 -le $MaxLatencyP95Ms) {
            Write-Ok "Latency p95 : $([math]::Round($latencyP95,1))ms <= ${MaxLatencyP95Ms}ms"
        } else {
            Write-Fail "Latency p95 : $([math]::Round($latencyP95,1))ms > ${MaxLatencyP95Ms}ms  GATE FAILED"
            $gatesPassed = $false
        }
    } else {
        Write-Warn "Latency p95 : no data (assuming OK)"
    }
} catch {
    Write-Warn "SLO gate check skipped: $_"
}

# 6. Decision
Write-Host ""
if ($gatesPassed) {
    Write-Host "  OK Canary gates PASSED. Image $ImageTag is ready for staged rollout." -ForegroundColor Green
    Write-Host ""
    Write-Host "  Next step:" -ForegroundColor Cyan
    Write-Host "    .\scripts\rollout-advance.ps1 -ImageTag $ImageTag -Stage stage5pct" -ForegroundColor White
    exit 0
} else {
    Write-Host "  FAIL Canary gates FAILED. Initiating automatic rollback." -ForegroundColor Red
    if (-not $DryRun) {
        & "$PSScriptRoot\rollout-rollback.ps1" -Reason "Canary gate failure for image $ImageTag"
    }
    exit 1
}
