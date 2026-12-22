param(
    [string]$BaseUrl = "http://127.0.0.1:8010",
    [int]$Iterations = 20,
    [int]$IntervalSeconds = 2,
    [switch]$Continuous,
    [switch]$DryRun
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

function Clamp-Int {
    param(
        [int]$Value,
        [int]$Min,
        [int]$Max
    )

    if ($Value -lt $Min) { return $Min }
    if ($Value -gt $Max) { return $Max }
    return $Value
}

function Get-RegionProfile {
    param([string]$Region)

    switch ($Region.ToLowerInvariant()) {
        "de" { return @{ Latency = 42; Loss = 1 } }
        "fr" { return @{ Latency = 48; Loss = 1 } }
        "nl" { return @{ Latency = 36; Loss = 1 } }
        "uk" { return @{ Latency = 40; Loss = 1 } }
        "us" { return @{ Latency = 90; Loss = 2 } }
        "jp" { return @{ Latency = 115; Loss = 2 } }
        default { return @{ Latency = 70; Loss = 2 } }
    }
}

Write-Host "Fetching healthy nodes from $BaseUrl ..."
$nodesResponse = Invoke-RestMethod -Method Get -Uri "$BaseUrl/v1/nodes"
$nodes = @($nodesResponse.nodes | Where-Object { $_.status -eq "healthy" })

if ($nodes.Count -eq 0) {
    throw "No healthy nodes found."
}

Write-Host "Found $($nodes.Count) healthy node(s)."

$tick = 0
while ($true) {
    $tick += 1

    foreach ($node in $nodes) {
        $profile = Get-RegionProfile -Region $node.region

        $sessionLoad = if ($node.max_sessions -gt 0) {
            [math]::Round(($node.active_sessions / [double]$node.max_sessions) * 100)
        }
        else {
            10
        }

        $wave = [math]::Sin(($tick / 4.0) + ($node.name.Length % 3)) * 10
        $jitter = Get-Random -Minimum -8 -Maximum 9

        $latency = Clamp-Int -Value ([int][math]::Round($profile.Latency + $wave + $jitter)) -Min 8 -Max 800

        $lossBase = $profile.Loss + (Get-Random -Minimum 0 -Maximum 3)
        $lossSpike = if ((Get-Random -Minimum 1 -Maximum 100) -le 8) { Get-Random -Minimum 6 -Maximum 14 } else { 0 }
        $packetLoss = Clamp-Int -Value ($lossBase + $lossSpike) -Min 0 -Max 100

        $loadDrift = Get-Random -Minimum -6 -Maximum 11
        $load = Clamp-Int -Value ($sessionLoad + [int][math]::Round($wave / 2.0) + $loadDrift) -Min 1 -Max 100

        $payload = @{
            node_id = $node.id
            latency_ms = $latency
            packet_loss_percent = $packetLoss
            load_percent = $load
        }

        if ($DryRun) {
            Write-Host ("[DRY RUN] {0} ({1}) -> latency={2}ms loss={3}% load={4}%" -f $node.name, $node.region, $latency, $packetLoss, $load)
            continue
        }

        Invoke-RestMethod -Method Post -Uri "$BaseUrl/v1/telemetry/health" `
            -ContentType "application/json" `
            -Body ($payload | ConvertTo-Json) | Out-Null

        Write-Host ("[{0}] {1} ({2}) -> latency={3}ms loss={4}% load={5}%" -f $tick, $node.name, $node.region, $latency, $packetLoss, $load)
    }

    if (-not $Continuous -and $tick -ge $Iterations) {
        break
    }

    Start-Sleep -Seconds $IntervalSeconds
}

if (-not $DryRun) {
    Write-Host ""
    Write-Host "Latest quality scores:"
    $quality = Invoke-RestMethod -Method Get -Uri "$BaseUrl/v1/telemetry/nodes/quality"
    $quality.node_quality_scores |
        Sort-Object quality_score |
        Select-Object name, region, avg_latency_ms, avg_packet_loss_percent, avg_load_percent, quality_score, sample_count |
        Format-Table -AutoSize
}
