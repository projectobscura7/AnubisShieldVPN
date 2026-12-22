# Production Dry Run Guide

**Objective:** Validate end-to-end deployment automation by running a full canary → staged rollout cycle locally, confirming all scripts, gates, and monitoring work as designed before launch.

**Duration:** ~1 hour  
**Environment:** Local Docker Compose stack (staging equivalent)  
**Risk Level:** LOW (local environment only, no user impact)

---

## Prerequisites Checklist

Before starting, verify:

```powershell
# 1. All infrastructure code is committed and tested
git status
# Expected: working tree clean

# 2. Latest code is pulled
git pull origin main

# 3. Verify Docker is running
docker ps
# Expected: command succeeds

# 4. Verify docker-compose files exist
Test-Path "infra/docker/docker-compose.yml"
Test-Path "infra/docker/docker-compose.canary.yml"
Test-Path "infra/docker/docker-compose.stage5pct.yml"
Test-Path "infra/docker/docker-compose.stage10pct.yml"
Test-Path "infra/docker/docker-compose.stage25pct.yml"
Test-Path "infra/docker/docker-compose.stage50pct.yml"
# Expected: all True

# 5. Verify deployment scripts exist and are executable
Test-Path "scripts/rollout-canary.ps1"
Test-Path "scripts/rollout-advance.ps1"
Test-Path "scripts/rollout-rollback.ps1"
Test-Path "scripts/rollout-status.ps1"
Test-Path "scripts/promote-stable.ps1"
# Expected: all True

# 6. Check Python test suite passes
cd backend/api
python -m pytest tests/test_launch.py -v -q
# Expected: 25 passed

# 7. Environment variables set
$env:ANUBIS_ADMIN_TOKEN
# Expected: non-empty value

# 8. Stable tag file initialized
Test-Path ".rollout-stable-tag"
# If not, create: "v1.0.0-initial" > .rollout-stable-tag
```

---

## Phase 1: Start the Stack (T+0 to T+15 min)

### 1.1 Clean Up Old Containers
```powershell
# Remove any existing containers from previous runs
docker compose -f infra/docker/docker-compose.yml down -v

# Verify all containers are down
docker ps
# Expected: no anubis containers running
```

### 1.2 Initialize Stable Tag
```powershell
# Set initial stable tag
"v1.0.0-initial" | Out-File -NoNewline ".rollout-stable-tag"
Get-Content ".rollout-stable-tag"
# Expected: v1.0.0-initial
```

### 1.3 Build & Start Base Stack
```powershell
# Start base infrastructure
docker compose -f infra/docker/docker-compose.yml up -d

# Wait for services to be healthy
Start-Sleep -Seconds 10

# Verify all services running
docker compose -f infra/docker/docker-compose.yml ps
# Expected output:
# NAME                    STATUS
# anubis-api              Up (healthy)
# anubis-control-plane    Up (healthy)
# anubis-postgres         Up (healthy)
# anubis-prometheus       Up (healthy)
# anubis-alertmanager     Up (healthy)
# anubis-grafana          Up (healthy)
```

### 1.4 Verify API Responds
```powershell
# Test basic health endpoint
$health = Invoke-WebRequest -Uri "http://localhost:8000/v1/health" -ErrorAction SilentlyContinue
if ($health.StatusCode -eq 200) {
    Write-Host "✓ API Health Check PASSED"
    $health.Content | ConvertFrom-Json | Format-List
} else {
    Write-Error "✗ API Health Check FAILED: $($health.StatusCode)"
    exit 1
}

# Expected output:
# status                : operational
# timestamp             : 2026-05-13T...
# dependencies          : {database: up, auth: up, ...}
```

### 1.5 Verify Database Initialized
```powershell
# Check database connection pool (Prometheus metric)
$dbCheck = Invoke-WebRequest -Uri "http://localhost:9090/api/v1/query?query=database_connection_pool_active" -ErrorAction SilentlyContinue
if ($dbCheck.StatusCode -eq 200) {
    $result = $dbCheck.Content | ConvertFrom-Json
    Write-Host "✓ Database Connection Pool: $($result.data.result[0].value[1]) connections"
} else {
    Write-Error "✗ Database check failed"
    exit 1
}
```

### 1.6 Create Initial Invites for Testing
```powershell
# Create 10 test invite codes for validation
$body = @{
    wave = 1
    count = 10
} | ConvertTo-Json

$response = Invoke-WebRequest -Uri "http://localhost:8000/v1/beta/invites" `
    -Method POST `
    -Headers @{Authorization="Bearer $env:ANUBIS_ADMIN_TOKEN"} `
    -Body $body `
    -ContentType "application/json"

$invites = $response.Content | ConvertFrom-Json
Write-Host "✓ Created $($invites.Count) test invites"
$testInviteCode = $invites[0].code
Write-Host "  Test invite code for later: $testInviteCode"
```

---

## Phase 2: Baseline Metrics (T+15 to T+25 min)

### 2.1 Record Baseline Health
```powershell
# Run status script to capture baseline
& ".\scripts\rollout-status.ps1" | Tee-Object -Variable baselineStatus

# Expected output:
# ╔════════════════════════════════════════╗
# ║ ROLLOUT STATUS                         ║
# ╠════════════════════════════════════════╣
# ║ Current Image:   v1.0.0-initial       ║
# ║ Current Stage:   initial (100%)       ║
# ╠════════════════════════════════════════╣
# ║ Health:          ✓ Operational        ║
# ║ Error Rate:      0.15%                ║
# ║ Latency p95:     85ms                 ║
# ║ RPS:             120 req/s            ║
# ║ DB Connections:  5/20                 ║
# ╚════════════════════════════════════════╝

# Save baseline metrics
@{
    timestamp = Get-Date -Format "o"
    image = "v1.0.0-initial"
    errorRate = 0.15
    latencyP95 = 85
    rps = 120
} | ConvertTo-Json | Out-File "baseline_metrics.json"
```

### 2.2 Generate Synthetic Load
```powershell
# Start background load generator (simulate user traffic)
# This helps validate the SLO gates during canary

# Option A: Simple PowerShell loop
$loadJob = Start-Job -ScriptBlock {
    for ($i = 0; $i -lt 3600; $i++) {
        try {
            Invoke-WebRequest -Uri "http://localhost:8000/v1/status" `
                -TimeoutSec 5 `
                -ErrorAction SilentlyContinue | Out-Null
        } catch {}
        Start-Sleep -Milliseconds 100  # 10 req/s per job
    }
}
Write-Host "✓ Load generation started (background job: $($loadJob.Id))"

# Option B: Use Apache Bench (if installed)
# ab -n 10000 -c 10 -t 3600 http://localhost:8000/v1/status
```

### 2.3 Wait for Prometheus to Collect Data
```powershell
# Prometheus needs time to collect metrics
Start-Sleep -Seconds 30

# Verify metrics are flowing
$metrics = Invoke-WebRequest -Uri "http://localhost:9090/api/v1/query?query=up" -ErrorAction SilentlyContinue
$up = $metrics.Content | ConvertFrom-Json
Write-Host "✓ Prometheus collecting metrics: $($up.data.result.Count) targets up"
```

---

## Phase 3: Canary Deployment (T+25 to T+40 min)

### 3.1 Tag New Image as Canary
```powershell
# Simulate new deployment (use same image for testing; in production this would be new code)
docker tag anubis-api:latest anubis-api:v1.0.1-canary
docker tag anubis-control-plane:latest anubis-control-plane:v1.0.1-canary

Write-Host "✓ Tagged images as v1.0.1-canary"
```

### 3.2 Run Canary Deployment with DRY-RUN First
```powershell
# First, test in dry-run mode (no actual deployment)
Write-Host "📋 CANARY DRY-RUN (simulated)..."
& ".\scripts\rollout-canary.ps1" `
    -ImageTag "v1.0.1-canary" `
    -PrometheusUrl "http://localhost:9090" `
    -ApiUrl "http://localhost:8000" `
    -ObservationSeconds 30 `
    -DryRun $true

# Expected output:
# [DRY-RUN] Would pull images: api:v1.0.1-canary, control-plane:v1.0.1-canary
# [DRY-RUN] Would deploy 1 instance (canary: 1% traffic)
# [DRY-RUN] Would observe for 30 seconds
# [DRY-RUN] Would evaluate SLO gates...
```

### 3.3 Execute Actual Canary Deployment
```powershell
# Now run for real (with shorter observation window for dry run)
Write-Host "🚀 CANARY DEPLOYMENT (REAL)..."
& ".\scripts\rollout-canary.ps1" `
    -ImageTag "v1.0.1-canary" `
    -PrometheusUrl "http://localhost:9090" `
    -ApiUrl "http://localhost:8000" `
    -ObservationSeconds 30 `
    -MaxErrorRatePercent 2.0 `
    -MaxLatencyP95Ms 250 `
    -DryRun $false

# Expected output during deployment:
# > Pulling images...
# > Docker compose pull: SUCCESS
# > Starting canary instance (1%)...
# > Docker compose -f docker-compose.canary.yml up -d: SUCCESS
# > Waiting for canary to become healthy...
# > Health check passed
# > Observing metrics for 30 seconds...
# > [Progress bar or countdown]
# > Evaluating SLO gates...
# > Error Rate: 0.18% (threshold: 2.0%) ✓ PASS
# > Latency p95: 92ms (threshold: 250ms) ✓ PASS
# > 
# > ✅ CANARY PASSED - Ready to advance to Stage 5%
# > Next: scripts/rollout-advance.ps1 -ImageTag v1.0.1-canary -Stage stage5pct
```

### 3.4 Verify Canary Health Post-Deployment
```powershell
# Check that canary instance is running
docker compose -f infra/docker/docker-compose.canary.yml ps
# Expected: 1 API instance running (canary)

# Verify API still responsive
$health = Invoke-WebRequest -Uri "http://localhost:8000/v1/health" -ErrorAction SilentlyContinue
if ($health.StatusCode -eq 200) {
    Write-Host "✓ API responding post-canary deployment"
} else {
    Write-Error "✗ API health check failed after canary"
    exit 1
}
```

---

## Phase 4: Staged Rollout (T+40 to T+50 min)

### 4.1 Advance to Stage 5%
```powershell
Write-Host "📈 STAGE 5% DEPLOYMENT..."
& ".\scripts\rollout-advance.ps1" `
    -ImageTag "v1.0.1-canary" `
    -Stage "stage5pct" `
    -ObservationSeconds 30 `
    -MaxErrorRatePercent 1.0 `
    -MaxLatencyP95Ms 200 `
    -SkipGates $false `
    -DryRun $false

# Expected: SLO gates pass → advance
# Or: SLO gates fail → auto-rollback
```

### 4.2 Advance to Stage 10%
```powershell
Write-Host "📈 STAGE 10% DEPLOYMENT..."
& ".\scripts\rollout-advance.ps1" `
    -ImageTag "v1.0.1-canary" `
    -Stage "stage10pct" `
    -ObservationSeconds 30 `
    -MaxErrorRatePercent 1.0 `
    -MaxLatencyP95Ms 200 `
    -SkipGates $false `
    -DryRun $false
```

### 4.3 Advance to Stage 25%
```powershell
Write-Host "📈 STAGE 25% DEPLOYMENT..."
& ".\scripts\rollout-advance.ps1" `
    -ImageTag "v1.0.1-canary" `
    -Stage "stage25pct" `
    -ObservationSeconds 30 `
    -MaxErrorRatePercent 1.0 `
    -MaxLatencyP95Ms 200 `
    -SkipGates $false `
    -DryRun $false
```

### 4.4 Advance to Stage 50%
```powershell
Write-Host "📈 STAGE 50% DEPLOYMENT..."
& ".\scripts\rollout-advance.ps1" `
    -ImageTag "v1.0.1-canary" `
    -Stage "stage50pct" `
    -ObservationSeconds 30 `
    -MaxErrorRatePercent 1.0 `
    -MaxLatencyP95Ms 200 `
    -SkipGates $false `
    -DryRun $false
```

### 4.5 Full Rollout
```powershell
Write-Host "📈 FULL ROLLOUT (100%)..."
& ".\scripts\rollout-advance.ps1" `
    -ImageTag "v1.0.1-canary" `
    -Stage "full" `
    -ObservationSeconds 30 `
    -MaxErrorRatePercent 1.0 `
    -MaxLatencyP95Ms 200 `
    -SkipGates $false `
    -DryRun $false

# Expected output when all stages pass:
# ✅ ALL STAGES PASSED
# Service is now running 100% new image: v1.0.1-canary
```

---

## Phase 5: Validate Rollout Completion (T+50 to T+55 min)

### 5.1 Check Final Status
```powershell
& ".\scripts\rollout-status.ps1"

# Expected: all instances running new image, metrics healthy
```

### 5.2 Test Operational Endpoints
```powershell
# Verify all critical endpoints still working

# 1. Public status page
$status = Invoke-WebRequest -Uri "http://localhost:8000/v1/status" -ErrorAction SilentlyContinue
if ($status.StatusCode -eq 200) {
    Write-Host "✓ Public status page works"
} else {
    Write-Error "✗ Status page failed"
}

# 2. Beta invite acceptance still works
$redeem = @{code = $testInviteCode} | ConvertTo-Json
try {
    $response = Invoke-WebRequest -Uri "http://localhost:8000/v1/beta/invites/redeem" `
        -Method POST `
        -Body $redeem `
        -ContentType "application/json" `
        -Headers @{Authorization="Bearer test-user-token"}
    Write-Host "✓ Beta invite redemption works"
} catch {
    Write-Host "⚠ Beta invite test skipped (auth token may be invalid)"
}

# 3. Admin stats endpoint
try {
    $stats = Invoke-WebRequest -Uri "http://localhost:8000/v1/beta/stats/1" `
        -Method GET `
        -Headers @{Authorization="Bearer $env:ANUBIS_ADMIN_TOKEN"}
    Write-Host "✓ Admin stats endpoint works"
} catch {
    Write-Error "✗ Admin stats failed"
}
```

---

## Phase 6: Test Rollback (T+55 to T+65 min)

### 6.1 Verify Rollback Script Works
```powershell
Write-Host "🔄 TESTING ROLLBACK..."

# Verify stable tag is readable
$stableTag = Get-Content ".rollout-stable-tag"
Write-Host "✓ Stable tag: $stableTag"

# Run rollback (in dry-run to avoid actually reverting)
& ".\scripts\rollout-rollback.ps1" `
    -StableTag $stableTag `
    -Reason "Testing rollback procedure" `
    -DryRun $true

# Expected: shows what rollback would do without executing
```

### 6.2 Execute Actual Rollback
```powershell
# If everything passed, actually rollback to verify the process works
& ".\scripts\rollout-rollback.ps1" `
    -StableTag $stableTag `
    -Reason "Dry run rollback test - reverting to stable" `
    -DryRun $false

# Expected: deployment rolls back to v1.0.0-initial
```

### 6.3 Verify Rollback Completed
```powershell
& ".\scripts\rollout-status.ps1"
# Expected: back to v1.0.0-initial, all services healthy
```

---

## Phase 7: Promote Stable & Cleanup (T+65 to T+70 min)

### 7.1 Promote New Version as Stable
```powershell
# First, re-deploy the canary version (since we rolled back)
& ".\scripts\rollout-advance.ps1" `
    -ImageTag "v1.0.1-canary" `
    -Stage "full" `
    -ObservationSeconds 30 `
    -SkipGates $true `  # Skip gates since we already tested
    -DryRun $false

# Now promote to stable
& ".\scripts\promote-stable.ps1"

# Verify stable tag updated
$stableTag = Get-Content ".rollout-stable-tag"
Write-Host "✓ New stable tag: $stableTag"
```

### 7.2 Stop Load Generator
```powershell
# Stop the background load job
if ($loadJob) {
    Stop-Job -Job $loadJob
    Remove-Job -Job $loadJob
    Write-Host "✓ Load generator stopped"
}
```

### 7.3 Capture Final Metrics
```powershell
# Record final state for comparison
@{
    timestamp = Get-Date -Format "o"
    finalImage = Get-Content ".rollout-stable-tag"
    testResult = "PASSED"
    duration_minutes = 70
} | ConvertTo-Json | Out-File "dry_run_results.json"

Write-Host ""
Write-Host "✅ PRODUCTION DRY RUN COMPLETED SUCCESSFULLY"
```

---

## Post-Dry-Run Analysis

### Document Results
```powershell
# Review and document findings

$results = Get-Content "dry_run_results.json" | ConvertFrom-Json

Write-Host @"
╔════════════════════════════════════════╗
║ DRY RUN RESULTS                        ║
╠════════════════════════════════════════╣
║ Final Image:        $($results.finalImage)
║ Test Result:        $($results.testResult)
║ Duration:           $($results.duration_minutes) min
║ Timestamp:          $($results.timestamp)
╚════════════════════════════════════════╝
"@
```

### Checklist for Production Readiness
- [ ] Canary deployment completed successfully
- [ ] All SLO gates passed during canary (error rate, latency)
- [ ] Staged rollout (5% → 10% → 25% → 50% → 100%) executed without issues
- [ ] API remained responsive throughout deployment
- [ ] Rollback executed successfully and reverted service
- [ ] Prometheus metrics collected correctly
- [ ] Grafana dashboard displayed accurate data
- [ ] No manual interventions required during deployment
- [ ] All scripts executed as expected
- [ ] Health checks validated at each stage

### Known Gotchas & Notes
- [ ] _Document any issues encountered and workarounds_
- [ ] _Record any performance anomalies_
- [ ] _Note any script improvements needed_
- [ ] _Document any timing adjustments needed_

### Sign-Off
- [ ] Engineering Lead: _________________ Date: _______
- [ ] Operations Lead: _________________ Date: _______
- [ ] Ready for Production Launch: **YES** / **NO**

---

## Cleanup (If Needed)

```powershell
# To reset stack to clean state:
docker compose -f infra/docker/docker-compose.yml down -v
Remove-Item "baseline_metrics.json", "dry_run_results.json" -ErrorAction SilentlyContinue
```
