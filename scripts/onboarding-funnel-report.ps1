param(
    [string]$ApiBaseUrl = "http://127.0.0.1:8000"
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

function Parse-Labels {
    param([Parameter(Mandatory = $true)][string]$LabelText)

    $map = @{}
    if ([string]::IsNullOrWhiteSpace($LabelText)) {
        return $map
    }

    foreach ($part in ($LabelText -split ',')) {
        $trimmed = $part.Trim()
        if ($trimmed -match '^([^=]+)="(.*)"$') {
            $map[$matches[1]] = $matches[2]
        }
    }
    return $map
}

function Parse-MetricLine {
    param(
        [Parameter(Mandatory = $true)][string]$Line,
        [Parameter(Mandatory = $true)][string]$MetricName
    )

    $pattern = '^' + [Regex]::Escape($MetricName) + '(?:\{([^}]*)\})?\s+([0-9eE+\-.]+)$'
    if ($Line -match $pattern) {
        $labelText = ""
        if ($null -ne $matches[1]) {
            $labelText = [string]$matches[1]
        }
        $labels = Parse-Labels -LabelText $labelText
        $value = [double]::Parse($matches[2], [System.Globalization.CultureInfo]::InvariantCulture)
        return @{ labels = $labels; value = $value }
    }
    return $null
}

$metricsUrl = "$ApiBaseUrl/metrics"
$raw = Invoke-WebRequest -UseBasicParsing -Uri $metricsUrl -TimeoutSec 10
$lines = $raw.Content -split "`n"

$stepCounts = @{}
$histBuckets = @()
$histCount = $null
$histSum = $null

foreach ($line in $lines) {
    $trimmed = $line.Trim()
    if ([string]::IsNullOrWhiteSpace($trimmed) -or $trimmed.StartsWith("#")) {
        continue
    }

    $stepMetric = Parse-MetricLine -Line $trimmed -MetricName "anubis_onboarding_step_total"
    if ($null -ne $stepMetric) {
        $step = if ($stepMetric.labels.ContainsKey("step")) { $stepMetric.labels["step"] } else { "unknown" }
        $result = if ($stepMetric.labels.ContainsKey("result")) { $stepMetric.labels["result"] } else { "unknown" }
        $key = "$step|$result"
        $stepCounts[$key] = [int][Math]::Round($stepMetric.value)
        continue
    }

    $bucketMetric = Parse-MetricLine -Line $trimmed -MetricName "anubis_onboarding_first_connection_ttv_seconds_bucket"
    if ($null -ne $bucketMetric) {
        if ($bucketMetric.labels.ContainsKey("le")) {
            $leValue = $bucketMetric.labels["le"]
            if ($leValue -eq "+Inf") {
                $bucketLe = [double]::PositiveInfinity
            } else {
                $bucketLe = [double]::Parse($leValue, [System.Globalization.CultureInfo]::InvariantCulture)
            }
            $histBuckets += [PSCustomObject]@{
                Le = $bucketLe
                Count = [int][Math]::Round($bucketMetric.value)
            }
        }
        continue
    }

    $countMetric = Parse-MetricLine -Line $trimmed -MetricName "anubis_onboarding_first_connection_ttv_seconds_count"
    if ($null -ne $countMetric) {
        $histCount = [int][Math]::Round($countMetric.value)
        continue
    }

    $sumMetric = Parse-MetricLine -Line $trimmed -MetricName "anubis_onboarding_first_connection_ttv_seconds_sum"
    if ($null -ne $sumMetric) {
        $histSum = [double]$sumMetric.value
        continue
    }
}

function Get-StepCount {
    param(
        [Parameter(Mandatory = $true)][string]$Step,
        [Parameter(Mandatory = $true)][string]$Result
    )

    $key = "$Step|$Result"
    if ($stepCounts.ContainsKey($key)) {
        return [int]$stepCounts[$key]
    }
    return 0
}

function Get-Conversion {
    param(
        [Parameter(Mandatory = $true)][int]$Numerator,
        [Parameter(Mandatory = $true)][int]$Denominator
    )

    if ($Denominator -le 0) {
        return "n/a"
    }
    return "{0:N1}%" -f (($Numerator / [double]$Denominator) * 100)
}

function Estimate-Percentile {
    param(
        [array]$Buckets,
        [Parameter(Mandatory = $true)][int]$TotalCount,
        [Parameter(Mandatory = $true)][double]$Percentile
    )

    if ($TotalCount -le 0 -or $Buckets.Count -eq 0) {
        return $null
    }

    $target = [Math]::Ceiling($TotalCount * $Percentile)
    foreach ($bucket in ($Buckets | Sort-Object Le)) {
        if ($bucket.Count -ge $target) {
            if ([double]::IsPositiveInfinity($bucket.Le)) {
                return $null
            }
            return [double]$bucket.Le
        }
    }
    return $null
}

$accountSuccess = Get-StepCount -Step "account_created" -Result "success"
$accountConflict = Get-StepCount -Step "account_created" -Result "conflict"
$accountTotalAttempts = $accountSuccess + $accountConflict
$deviceRegistered = Get-StepCount -Step "device_registered" -Result "registered"
$deviceUpdated = Get-StepCount -Step "device_registered" -Result "updated"
$deviceTotal = $deviceRegistered + $deviceUpdated
$firstConnectionSuccess = Get-StepCount -Step "first_vpn_connection" -Result "success"
$firstConnectionFailure = Get-StepCount -Step "first_vpn_connection" -Result "failure"
$firstConnectionAttempts = $firstConnectionSuccess + $firstConnectionFailure

$histSampleCount = 0
if ($null -ne $histCount) {
    $histSampleCount = [int]$histCount
}

$p50 = Estimate-Percentile -Buckets $histBuckets -TotalCount $histSampleCount -Percentile 0.50
$p90 = Estimate-Percentile -Buckets $histBuckets -TotalCount $histSampleCount -Percentile 0.90
$p95 = Estimate-Percentile -Buckets $histBuckets -TotalCount $histSampleCount -Percentile 0.95
$avg = if ($histSampleCount -gt 0 -and $null -ne $histSum) { $histSum / $histSampleCount } else { $null }

Write-Host ""
Write-Host "Anubis Onboarding Funnel Report" -ForegroundColor Cyan
Write-Host "Source: $metricsUrl"
Write-Host ""
Write-Host "Funnel Steps" -ForegroundColor Cyan
Write-Host ("- Account created (success): {0}" -f $accountSuccess)
Write-Host ("- Account created (conflict): {0}" -f $accountConflict)
Write-Host ("- Device registered (new): {0}" -f $deviceRegistered)
Write-Host ("- Device registered (updated): {0}" -f $deviceUpdated)
Write-Host ("- First VPN connection (success): {0}" -f $firstConnectionSuccess)
Write-Host ("- First VPN connection (failure): {0}" -f $firstConnectionFailure)
Write-Host ""
Write-Host "Conversion" -ForegroundColor Cyan
Write-Host ("- Account success rate: {0}" -f (Get-Conversion -Numerator $accountSuccess -Denominator $accountTotalAttempts))
Write-Host ("- Device registration per account: {0}" -f (Get-Conversion -Numerator $deviceTotal -Denominator $accountSuccess))
Write-Host ("- First connection success rate: {0}" -f (Get-Conversion -Numerator $firstConnectionSuccess -Denominator $firstConnectionAttempts))
Write-Host ("- End-to-end (account -> first success): {0}" -f (Get-Conversion -Numerator $firstConnectionSuccess -Denominator $accountSuccess))
Write-Host ""
Write-Host "Time To First Connection" -ForegroundColor Cyan
if ($histSampleCount -gt 0) {
    Write-Host ("- Samples: {0}" -f $histSampleCount)
    Write-Host ("- Average: {0:N1}s" -f $avg)
    Write-Host ("- P50 estimate: {0}" -f $(if ($null -ne $p50) { "{0:N1}s" -f $p50 } else { "n/a" }))
    Write-Host ("- P90 estimate: {0}" -f $(if ($null -ne $p90) { "{0:N1}s" -f $p90 } else { "n/a" }))
    Write-Host ("- P95 estimate: {0}" -f $(if ($null -ne $p95) { "{0:N1}s" -f $p95 } else { "n/a" }))
} else {
    Write-Host "- No first-connection timing samples yet"
}
Write-Host ""
