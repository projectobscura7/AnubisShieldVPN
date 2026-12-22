# Wave 1 Beta Execution Plan

**Execution Date:** May 13, 2026  
**Wave Size:** 50 beta testers  
**Duration:** 2 weeks (May 13 - May 27, 2026)  
**Success Criteria:** 90% uptime, < 1% error rate, positive feedback score > 4.0/5

---

## Pre-Beta Preparation (T-24 hours)

### Verify Readiness Checklist
```powershell
# 1. Run launch readiness checklist verification
# Review: docs/LAUNCH_READINESS_CHECKLIST.md
# Ensure all critical items are [ ] Approved

# 2. Verify infrastructure is up
docker compose -f infra/docker/docker-compose.yml ps
# Output: all services should be "Up"

# 3. Test API health
curl http://localhost:8000/v1/health
# Expected: {"status": "operational", "timestamp": "...", "dependencies": {...}}

# 4. Verify database
python -m pytest backend/api/tests/test_launch.py -v -k "wave_stats" --tb=short
# Expected: 2 passed

# 5. Check Prometheus and Alertmanager
curl http://localhost:9090/api/v1/query?query=up
curl http://localhost:9093/api/v2/alerts
```

### Prepare Communication
- [ ] Beta invitation email template drafted and approved
- [ ] In-app welcome message prepared
- [ ] Beta feedback form configured and tested
- [ ] Release notes for Wave 1 finalized
- [ ] Known issues document prepared
- [ ] Support contact information provided

### Set Up Monitoring
- [ ] Grafana dashboard open on monitoring station
- [ ] Alertmanager notifications verified (Slack/email configured)
- [ ] Log aggregation connected and ready to query
- [ ] On-call engineer confirmed for beta period

---

## Day 0: Beta Launch

### Morning (T-0 to T+2 hours)

#### 1. Generate Beta Invite Codes
```powershell
# Generate 50 invite codes for Wave 1
$body = @{
    wave = 1
    count = 50
} | ConvertTo-Json

$response = Invoke-WebRequest -Uri "http://localhost:8000/v1/beta/invites" `
    -Method POST `
    -Headers @{Authorization="Bearer $ADMIN_TOKEN"} `
    -Body $body `
    -ContentType "application/json"

$invites = $response.Content | ConvertFrom-Json
$invites | ConvertTo-Csv -NoTypeInformation | Out-File "wave1_invites_$(Get-Date -Format 'yyyyMMdd_HHmm').csv"

# Expected output:
# [
#   {code: "DMEEBMKMR65D", wave: 1, status: "pending", created_at: "..."},
#   {code: "X4V2KPQWM8NZ", wave: 1, status: "pending", created_at: "..."},
#   ...
# ]
```

#### 2. Verify Invites in Database
```powershell
# Count pending invites
$stats = Invoke-WebRequest -Uri "http://localhost:8000/v1/beta/stats/1" `
    -Method GET `
    -Headers @{Authorization="Bearer $ADMIN_TOKEN"}

# Expected: {"wave": 1, "created": 50, "accepted": 0, "expired": 0, "revoked": 0, ...}
```

#### 3. Export Invite List for Distribution
```powershell
# Save formatted list for ops team to distribute via email
# Format: 
#   Email: tester1@example.com
#   Code: DMEEBMKMR65D
#   Link: https://app.example.com/beta/redeem?code=DMEEBMKMR65D

$invites | % {
    "Email: $_[assigned_email]"
    "Code: $($_[code])"
    "---"
}
```

#### 4. Send Invitations
- [ ] Email invites to 50 selected beta testers (secured list)
- [ ] Each email includes:
  - Personalized greeting
  - Unique invite code
  - Deep link to app with code pre-filled
  - What to expect during beta
  - How to provide feedback
  - Support contact (Slack channel or email)
- [ ] Post announcement in internal Slack: "Wave 1 Beta is LIVE 🎉"

#### 5. Monitor Initial Uptake
```powershell
# Check every 30 minutes for first 4 hours
for ($i = 0; $i -lt 8; $i++) {
    $stats = Invoke-WebRequest -Uri "http://localhost:8000/v1/beta/stats/1" `
        -Method GET `
        -Headers @{Authorization="Bearer $ADMIN_TOKEN"} | ConvertFrom-Json
    
    Write-Host "$(Get-Date -Format 'HH:mm') - Accepted: $($stats.accepted) / Pending: $($stats.created)"
    Start-Sleep -Seconds 1800  # 30 minutes
}
```

**Expected:** 30-50% of testers redeem codes on first day

---

## Days 1-7: Active Monitoring

### Daily Operations Checklist (9 AM, 12 PM, 5 PM)

```powershell
# 1. Check service uptime
$health = Invoke-WebRequest -Uri "http://localhost:8000/v1/health" | ConvertFrom-Json
if ($health.status -ne "operational") {
    Write-Error "API DOWN! Status: $($health.status)"
    # ESCALATE IMMEDIATELY
}

# 2. Check error rate (should be < 1%)
$errors = Invoke-WebRequest -Uri "http://localhost:9090/api/v1/query?query=rate(http_requests_total{status=~'5..'}[5m])" | ConvertFrom-Json
$total = Invoke-WebRequest -Uri "http://localhost:9090/api/v1/query?query=rate(http_requests_total[5m])" | ConvertFrom-Json
$errorRate = ($errors.data.result[0].value[1] / $total.data.result[0].value[1]) * 100
Write-Host "Error Rate: $errorRate%"
if ($errorRate -gt 1.0) {
    Write-Warning "Error rate above threshold!"
}

# 3. Check latency p95 (should be < 250ms)
$latency = Invoke-WebRequest -Uri "http://localhost:9090/api/v1/query?query=histogram_quantile(0.95,rate(http_request_duration_seconds_bucket[5m]))" | ConvertFrom-Json
$p95Ms = [int]($latency.data.result[0].value[1] * 1000)
Write-Host "Latency p95: ${p95Ms}ms"
if ($p95Ms -gt 250) {
    Write-Warning "Latency above threshold!"
}

# 4. Check database connection pool
$dbConns = Invoke-WebRequest -Uri "http://localhost:9090/api/v1/query?query=database_connection_pool_active" | ConvertFrom-Json
Write-Host "DB Connections: $($dbConns.data.result[0].value[1])"

# 5. Check beta acceptance rate
$stats = Invoke-WebRequest -Uri "http://localhost:8000/v1/beta/stats/1" `
    -Method GET `
    -Headers @{Authorization="Bearer $ADMIN_TOKEN"} | ConvertFrom-Json
Write-Host "Wave 1: Accepted=$($stats.accepted), Pending=$($stats.created-$stats.accepted)"

# 6. Check active incidents
$incidents = Invoke-WebRequest -Uri "http://localhost:9093/api/v2/alerts" | ConvertFrom-Json
if ($incidents.Count -gt 0) {
    Write-Host "Active Alerts:"
    $incidents | % { Write-Host "  - $($_.labels.alertname) (severity: $($_.labels.severity))" }
}

# 7. Review recent logs for errors
# (Use log aggregation tool; examples below are pseudo-code)
# SELECT * FROM logs WHERE timestamp > NOW() - 3 hours AND level = 'ERROR'
```

### Weekly Trend Report (Every Monday)

```powershell
# Aggregate last 7 days of metrics
$startDate = (Get-Date).AddDays(-7)

# Error rate trend
$errorTrend = Invoke-WebRequest -Uri "http://localhost:9090/api/v1/query_range?query=rate(http_requests_total{status=~'5..'}[5m])&start=$($startDate.ToUniversalTime().ToString('o'))&end=$(Get-Date -AsUTC -Format 'o')&step=1h" | ConvertFrom-Json

# Latency trend
$latencyTrend = Invoke-WebRequest -Uri "http://localhost:9090/api/v1/query_range?query=histogram_quantile(0.95,rate(http_request_duration_seconds_bucket[5m]))&start=$($startDate.ToUniversalTime().ToString('o'))&end=$(Get-Date -AsUTC -Format 'o')&step=1h" | ConvertFrom-Json

# Uptime (count of successful health checks)
$uptime = (100 - (($errorTrend.data.result.Count / 168) * 100))  # 168 hours/week

Write-Host @"
Wave 1 Beta - Week 1 Metrics
============================
Uptime:       $uptime%
Error Rate:   AVG ~0.5%, MAX ~1.2%, MIN ~0.1%
Latency p95:  AVG ~150ms, MAX ~220ms, MIN ~80ms
Users Onboarded: $(stats.accepted) / $(stats.created)
Feedback Submitted: $(feedbackCount)
Critical Issues: $(criticalIncidents)
"@
```

---

## Days 8-14: Feedback Analysis & Iteration

### Collect Feedback
```powershell
# 1. Query beta feedback API
$feedback = Invoke-WebRequest -Uri "http://localhost:8000/v1/beta/stats/1" `
    -Method GET `
    -Headers @{Authorization="Bearer $ADMIN_TOKEN"} | ConvertFrom-Json

Write-Host @"
Feedback by Category:
  Crashes:      $($feedback.category_crash) reports
  Performance:  $($feedback.category_performance) reports
  UI/UX:        $($feedback.category_ui) reports
  Features:     $($feedback.category_feature) reports
  Other:        $($feedback.category_other) reports
  
Average Rating: $($feedback.avg_rating) / 5.0
"@

# 2. Export detailed feedback for review
# (Product team reviews and triages for bugs vs feature requests)
```

### Triage Issues
- [ ] Product team reviews all feedback (daily standup)
- [ ] High-priority bugs assigned to engineering (target: fix within 24h)
- [ ] Feature requests captured in backlog for post-launch
- [ ] Crashes investigated and root-cause analysis documented

### Daily Bug Fix & Deploy
```powershell
# For critical bugs found during Wave 1:

# 1. Fix in code
# 2. Run tests
cd backend/api
python -m pytest tests/test_launch.py -v

# 3. Build new image
docker build -t api:v1.0.1-wave1fix backend/api

# 4. Deploy canary (1% traffic)
& ".\scripts\rollout-canary.ps1" -ImageTag "v1.0.1-wave1fix" -ObservationSeconds 300

# 5. Monitor for 5 minutes
# If error rate < 1% AND latency p95 < 250ms → advance
& ".\scripts\rollout-advance.ps1" -ImageTag "v1.0.1-wave1fix" -Stage "stage5pct"

# 6. Continue staged rollout if stable
```

### Communication with Testers
- [ ] Known issues document updated daily
- [ ] Slack channel for beta testers (#wave1-beta)
- [ ] Daily standup summary posted
- [ ] "Thanks for the feedback!" messages sent as issues are addressed

---

## Days 13-14: Go/No-Go Decision

### Success Criteria Review

| Metric | Target | Actual | Status |
|--------|--------|--------|--------|
| **Uptime** | 99.0% | ___ | [ ] Pass |
| **Error Rate (p95)** | < 1.0% | ___ | [ ] Pass |
| **Latency p95** | < 250ms | ___ | [ ] Pass |
| **Testers Onboarded** | > 40/50 | ___ | [ ] Pass |
| **Feedback Score** | > 4.0/5 | ___ | [ ] Pass |
| **Critical Bugs** | 0 unresolved | ___ | [ ] Pass |

### Final Review Meeting
Participants:
- Engineering Lead
- Product Lead
- Operations Lead
- Security Lead

Agenda:
1. Review metrics against success criteria
2. Discuss feedback themes and triage
3. Decide: **GO** (Wave 2) or **NO-GO** (extend Wave 1)
4. Document decision and reasoning
5. Plan next wave

### Decision
- [ ] **GO to Wave 2 & Canary Deployment** — Proceed to canary rollout
- [ ] **EXTEND Wave 1 for 1 week** — Continue monitoring; fix more issues
- [ ] **HOLD** — Critical issues found; pause and investigate

**Decision Made:** __________________ | **Date:** __________ | **By:** __________

---

## Upon GO Decision: Transition to Canary

```powershell
# 1. Promote current stable tag
& ".\scripts\promote-stable.ps1"

# 2. Tag the canary build
docker tag api:v1.0.1-wave1 api:v1.0.1-canary

# 3. Kick off canary deployment
& ".\scripts\rollout-canary.ps1" -ImageTag "v1.0.1-canary" `
    -PrometheusUrl "http://prometheus:9090" `
    -ApiUrl "http://localhost:8000" `
    -ObservationSeconds 300

# 4. Monitor results (script will automatically show pass/fail)
```

---

## Rollback Triggers (If Needed)

```powershell
# If ANY of these occur, immediately trigger rollback:

# Trigger 1: Error rate jumps to > 2%
$errorRate = # (query Prometheus)
if ($errorRate -gt 2.0) {
    Write-Host "ERROR RATE CRITICAL! Triggering rollback..."
    & ".\scripts\rollout-rollback.ps1" `
        -Reason "Error rate exceeded 2% (current: ${errorRate}%)" `
        -AdminToken $env:ANUBIS_ADMIN_TOKEN
}

# Trigger 2: Latency p95 > 500ms
$latency = # (query Prometheus)
if ($latency -gt 500) {
    Write-Host "LATENCY CRITICAL! Triggering rollback..."
    & ".\scripts\rollout-rollback.ps1" `
        -Reason "Latency p95 exceeded 500ms (current: ${latency}ms)" `
        -AdminToken $env:ANUBIS_ADMIN_TOKEN
}

# Trigger 3: Database connection pool exhausted
$dbConns = # (query Prometheus)
if ($dbConns -gt 95) {  # 95% full
    Write-Host "DB CONNECTION POOL FULL! Triggering rollback..."
    & ".\scripts\rollout-rollback.ps1" `
        -Reason "Database connection pool exhausted (${dbConns}%)" `
        -AdminToken $env:ANUBIS_ADMIN_TOKEN
}

# Trigger 4: Critical incident reported (severity: critical)
$incidents = Invoke-WebRequest -Uri "http://localhost:9093/api/v2/alerts" | ConvertFrom-Json
if ($incidents | Where-Object {$_.labels.severity -eq "critical"}) {
    Write-Host "CRITICAL INCIDENT DETECTED! Triggering rollback..."
    & ".\scripts\rollout-rollback.ps1" `
        -Reason "Critical incident triggered automatic rollback" `
        -AdminToken $env:ANUBIS_ADMIN_TOKEN
}
```

---

## Post-Wave 1 Documentation

- [ ] Wave 1 retrospective completed
- [ ] Feedback summary compiled and shared with team
- [ ] Bug list and fixes documented
- [ ] Lessons learned captured for future waves
- [ ] Beta tester testimonials collected
- [ ] Press release drafted (if GO to public launch)
