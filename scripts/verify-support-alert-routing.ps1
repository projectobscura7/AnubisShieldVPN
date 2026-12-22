param(
    [string]$AlertmanagerBaseUrl = "http://127.0.0.1:9093",
    [switch]$KeepAlert
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$testAlertName = "SupportQueueBacklogCritical"
$startsAt = (Get-Date).ToUniversalTime().ToString("o")
$endsAt = (Get-Date).ToUniversalTime().AddMinutes(5).ToString("o")

$payload = @(
    @{
        labels = @{
            alertname = $testAlertName
            severity = "critical"
            service = "support"
            team = "support_ops"
        }
        annotations = @{
            summary = "Synthetic support backlog critical test"
            description = "Manual alert injection to validate support critical routing."
        }
        startsAt = $startsAt
        endsAt = $endsAt
    }
) | ConvertTo-Json -Depth 6

if ($payload.TrimStart().StartsWith("{")) {
    $payload = "[$payload]"
}

function Get-FiringSupportAlert {
    param(
        [Parameter(Mandatory = $true)]
        [array]$Alerts
    )

    return $Alerts | Where-Object {
        $_.labels.alertname -eq $testAlertName -and
        $_.labels.team -eq "support_ops" -and
        $_.labels.severity -eq "critical" -and
        $_.status.state -eq "active"
    } | Select-Object -First 1
}

Write-Host "Posting synthetic support critical alert to $AlertmanagerBaseUrl ..."
Invoke-RestMethod -Uri "$AlertmanagerBaseUrl/api/v2/alerts" -Method Post -ContentType "application/json" -Body $payload | Out-Null

$maxAttempts = 12
$firing = $null
for ($attempt = 1; $attempt -le $maxAttempts; $attempt++) {
    Start-Sleep -Seconds 1
    $alerts = Invoke-RestMethod -Uri "$AlertmanagerBaseUrl/api/v2/alerts" -Method Get
    $firing = Get-FiringSupportAlert -Alerts $alerts
    if ($null -ne $firing) {
        break
    }
}

if ($null -eq $firing) {
    throw "SupportQueueBacklogCritical did not appear as active in Alertmanager within timeout."
}

Write-Host "Success: support critical alert is active in Alertmanager." -ForegroundColor Green
Write-Host "Matched labels:" -ForegroundColor Green
Write-Host "  alertname=$($firing.labels.alertname)"
Write-Host "  severity=$($firing.labels.severity)"
Write-Host "  service=$($firing.labels.service)"
Write-Host "  team=$($firing.labels.team)"

if (-not $KeepAlert) {
    $resolvePayload = @(
        @{
            labels = @{
                alertname = $testAlertName
                severity = "critical"
                service = "support"
                team = "support_ops"
            }
            annotations = @{
                summary = "Synthetic support backlog critical test"
                description = "Manual alert injection to validate support critical routing."
            }
            startsAt = $startsAt
            endsAt = (Get-Date).ToUniversalTime().AddSeconds(-1).ToString("o")
        }
    ) | ConvertTo-Json -Depth 6

    if ($resolvePayload.TrimStart().StartsWith("{")) {
        $resolvePayload = "[$resolvePayload]"
    }

    Invoke-RestMethod -Uri "$AlertmanagerBaseUrl/api/v2/alerts" -Method Post -ContentType "application/json" -Body $resolvePayload | Out-Null
    Write-Host "Synthetic alert marked as resolved." -ForegroundColor Yellow
}
