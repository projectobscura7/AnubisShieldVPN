#!/usr/bin/env pwsh
# rollout-status.ps1
# Show the current rollout stage, image tag, SLO snapshot, and recent alerts.
#
# Usage:
#   .\scripts\rollout-status.ps1
#   .\scripts\rollout-status.ps1 -PrometheusUrl http://prometheus:9090

param(
    [string]$PrometheusUrl   = "http://localhost:9090",
    [string]$AlertmanagerUrl = "http://localhost:9093",
    [string]$ApiUrl          = "http://localhost:8000",
    [string]$ControlPlaneUrl = "http://localhost:8010"
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "SilentlyContinue"

$repoRoot      = Resolve-Path "$PSScriptRoot\.."
$stableTagFile = Join-Path $repoRoot ".rollout-stable-tag"

# helpers

function Query-Prometheus([string]$query) {
    try {
        $encoded  = [uri]::EscapeDataString($query)
        $response = Invoke-RestMethod -Uri "$PrometheusUrl/api/v1/query?query=$encoded" -TimeoutSec 5
        if ($response.status -ne "success") { return $null }
        if ($response.data.result.Count -eq 0) { return $null }
        return [double]$response.data.result[0].value[1]
    } catch { return $null }
}

function Get-ServiceStatus([string]$url, [string]$name) {
    try {
        $r = Invoke-WebRequest -Uri "$url/health/live" -TimeoutSec 4 -UseBasicParsing
        if ($r.StatusCode -eq 200) {
            return @{ Name = $name; Status = "HEALTHY"; Color = "Green" }
        }
    } catch {}
    return @{ Name = $name; Status = "DOWN"; Color = "Red" }
}

function Format-Metric([string]$label, $value, [string]$unit, [double]$warnAt, [double]$critAt, [bool]$lowerIsBetter = $true) {
    if ($null -eq $value) {
        Write-Host ("  {0,-22} : N/A" -f $label) -ForegroundColor DarkGray
        return
    }
    $display = "$([math]::Round($value, 2))$unit"
    $color = "Green"
    if ($lowerIsBetter) {
        if ($value -ge $critAt) { $color = "Red" }
        elseif ($value -ge $warnAt) { $color = "Yellow" }
    } else {
        if ($value -le $critAt) { $color = "Red" }
        elseif ($value -le $warnAt) { $color = "Yellow" }
    }
    Write-Host ("  {0,-22} : " -f $label) -NoNewline
    Write-Host $display -ForegroundColor $color
}

# main

Write-Host ""
Write-Host "AnubisShield VPN - Rollout Status" -ForegroundColor Cyan
Write-Host ("UTC: {0}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss")) -ForegroundColor Cyan

# ─── current image / stage ────────────────────────────────────────────────────
Write-Host ""
Write-Host "  IMAGE / STAGE" -ForegroundColor Cyan
$stableTag = if (Test-Path $stableTagFile) { (Get-Content $stableTagFile -Raw).Trim() } else { "unknown" }
Write-Host ("  {0,-22} : {1}" -f "Stable tag", $stableTag)

$currentTag = $env:ANUBIS_IMAGE_TAG
if (-not [string]::IsNullOrWhiteSpace($currentTag)) {
    Write-Host ("  {0,-22} : {1}" -f "Deployed tag", $currentTag)
}
$currentStage = $env:ANUBIS_ROLLOUT_STAGE
$currentPct   = $env:ANUBIS_ROLLOUT_PCT
if (-not [string]::IsNullOrWhiteSpace($currentStage)) {
    Write-Host ("  {0,-22} : {1} ({2}%)" -f "Rollout stage", $currentStage, $currentPct)
}

# ─── service health ───────────────────────────────────────────────────────────
Write-Host ""
Write-Host "  SERVICE HEALTH" -ForegroundColor Cyan
foreach ($svc in @(
    @{ Url = $ApiUrl;          Name = "API" },
    @{ Url = $ControlPlaneUrl; Name = "Control Plane" }
)) {
    $s = Get-ServiceStatus $svc.Url $svc.Name
    Write-Host ("  {0,-22} : " -f $s.Name) -NoNewline
    Write-Host $s.Status -ForegroundColor $s.Color
}

# ─── SLO metrics ──────────────────────────────────────────────────────────────
Write-Host ""
Write-Host "  SLO METRICS (last 5m)" -ForegroundColor Cyan

$errorRate  = Query-Prometheus '(((sum(rate(anubis_api_http_requests_total{status=~"5.."}[5m])) + sum(rate(anubis_control_plane_http_requests_total{status=~"5.."}[5m])) ) / (sum(rate(anubis_api_http_requests_total[5m])) + sum(rate(anubis_control_plane_http_requests_total[5m])))) * 100) or vector(0)'
$latencyP95 = Query-Prometheus 'histogram_quantile(0.95, (sum by (le) (rate(anubis_api_http_request_duration_seconds_bucket[5m])) + sum by (le) (rate(anubis_control_plane_http_request_duration_seconds_bucket[5m])))) * 1000'
$rps        = Query-Prometheus 'sum(rate(anubis_api_http_requests_total[5m])) + sum(rate(anubis_control_plane_http_requests_total[5m])) or vector(0)'
$dbConns    = Query-Prometheus 'sum(pg_stat_activity_count{state="active"}) / max(pg_settings_max_connections) * 100'

Format-Metric "Error rate"        $errorRate  "%" 1.0 2.0   $true
Format-Metric "Latency p95"       $latencyP95 "ms" 150 250  $true
Format-Metric "Requests/sec"      $rps        " rps" 0 0    $false
Format-Metric "DB connections"    $dbConns    "" 80 90      $true

# ─── active alerts ────────────────────────────────────────────────────────────
Write-Host ""
Write-Host "  ACTIVE ALERTS" -ForegroundColor Cyan
try {
    $alerts = Invoke-RestMethod -Uri "$AlertmanagerUrl/api/v2/alerts?active=true&silenced=false" -TimeoutSec 5
    if ($alerts.Count -eq 0) {
        Write-Host "  (none)" -ForegroundColor Green
    } else {
        foreach ($a in $alerts) {
            $name     = $a.labels.alertname
            $severity = $a.labels.severity
            $color    = if ($severity -eq "critical") { "Red" } elseif ($severity -eq "warning") { "Yellow" } else { "White" }
            Write-Host ("  [{0}] {1}" -f $severity.ToUpper(), $name) -ForegroundColor $color
        }
    }
} catch {
    Write-Host "  (Alertmanager unreachable)" -ForegroundColor DarkGray
}

# ─── error budget ─────────────────────────────────────────────────────────────
Write-Host ""
Write-Host "  ERROR BUDGET (99.9% uptime SLO)" -ForegroundColor Cyan

# Determine how long the API has actually been running so we don't count
# pre-start time as downtime (which inflates the budget consumption when the
# stack is newer than 30 days).
$startTimeSec = Query-Prometheus 'min(process_start_time_seconds{job="api"})'
$nowUnix      = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()

if ($null -ne $startTimeSec -and $startTimeSec -gt 0) {
    $windowSec  = [long]($nowUnix - $startTimeSec)
    $windowSec  = [math]::Max($windowSec, 60)          # at least 1m to avoid division by zero
    $windowSec  = [math]::Min($windowSec, 30 * 86400)  # cap at 30 days

    $windowDays = [math]::Round($windowSec / 86400, 2)
    $windowLabel = if ($windowSec -lt 30 * 86400) { "since start ($windowDays d)" } else { "30-day" }

    $availability = Query-Prometheus "avg_over_time(up{job=`"api`"}[${windowSec}s]) * 100"
    if ($null -ne $availability) {
        # Allowed downtime scaled to actual window (43.2 min per 30-day period)
        $allowedMin   = ($windowSec / (30 * 86400)) * 43.2
        $downtimeMin  = (100 - $availability) * $windowSec / 60 / 100
        $budgetUsedPct = if ($allowedMin -gt 0) { [math]::Round(($downtimeMin / $allowedMin) * 100, 1) } else { 0 }
        $budgetColor  = if ($budgetUsedPct -ge 90) { "Red" } elseif ($budgetUsedPct -ge 75) { "Yellow" } else { "Green" }
        Write-Host ("  {0,-22} : {1}%" -f "Uptime ($windowLabel)", [math]::Round($availability, 4))
        Write-Host ("  {0,-22} : " -f "Budget consumed") -NoNewline
        Write-Host "$budgetUsedPct%" -ForegroundColor $budgetColor
    } else {
        Write-Host "  (Prometheus unreachable)" -ForegroundColor DarkGray
    }
} else {
    # Fallback: no process_start_time, use a 1h rolling window
    $availability = Query-Prometheus 'avg_over_time(up{job="api"}[1h]) * 100'
    if ($null -ne $availability) {
        Write-Host ("  {0,-22} : {1}% (1h window)" -f "Uptime", [math]::Round($availability, 4))
    } else {
        Write-Host "  (Prometheus unreachable)" -ForegroundColor DarkGray
    }
}

Write-Host ""
Write-Host "  Prometheus : $PrometheusUrl"
Write-Host "  Grafana    : http://localhost:3000  (admin/admin)"
Write-Host ""
