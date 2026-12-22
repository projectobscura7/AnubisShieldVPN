# Launch Day Playbooks — AnubisShield VPN

Specific, step-by-step procedures for the Wave 1 beta launch, canary deployment,
and public store launch events. These supplement `OPERATIONAL_RUNBOOKS.md`.

---

## Table of Contents

1. [Wave 1 Beta Launch (Internal Team)](#1-wave-1-beta-launch)
2. [Canary Deployment Day](#2-canary-deployment-day)
3. [Staged Rollout Gate Review](#3-staged-rollout-gate-review)
4. [App Store Submission Day](#4-app-store-submission-day)
5. [Public Launch Day](#5-public-launch-day)
6. [High-Traffic Spike Response](#6-high-traffic-spike-response)
7. [Rollback Decision Criteria](#7-rollback-decision-criteria)
8. [Post-Launch Daily Monitoring Checklist](#8-daily-monitoring-checklist)

---

## 1. Wave 1 Beta Launch

**Audience**: 10 internal engineers
**Goal**: Smoke test — catch P0 regressions before external users

### Pre-Launch Checklist (Day Before)

```
□ staging environment healthy (all /health/live endpoints 200)
□ .rollout-stable-tag file written with current stable image tag
□ ANUBIS_ADMIN_TOKEN set in on-call engineer's shell
□ Sentry project created and DSN configured in mobile build
□ Firebase App Distribution group "wave1-internal" configured
□ Beta APK signed with debug key and distributed via Firebase
□ Internal Slack channel #anubis-beta created with all testers invited
□ Issue tracker labels: P0, P1, P2, P3 created
□ Monitoring dashboard loaded: http://localhost:3000 (Grafana)
□ Prometheus alerts verified firing in test (run: .\scripts\rollout-status.ps1)
```

### Launch Steps (Launch Day)

1. **Start services**
   ```powershell
   .\scripts\start-local-no-docker.ps1   # dev
   # or for staging:
   .\scripts\start-staging.ps1
   ```

2. **Verify baseline metrics**
   ```powershell
   .\scripts\rollout-status.ps1
   ```
   Expected: API=HEALTHY, ControlPlane=HEALTHY, Error rate <1%, Latency p95 <150ms

3. **Notify testers via Slack** (#anubis-beta)
   > Wave 1 beta is live! APK link: [Firebase link]. Please test:
   > 1. Sign-up → first connection
   > 2. Server switching
   > 3. Kill switch (airplane mode while connected)
   > Report issues at [issue tracker link]

4. **Open Grafana** and pin the Production dashboard for the shift

### Monitoring During Wave 1 (Hourly)

| Metric | Check | Alert Threshold |
|--------|-------|----------------|
| Crash-free rate | Sentry dashboard | < 95% → P0 |
| Connection success | API logs | < 90% → P1 |
| API error rate | Grafana | > 5% → investigate |
| Memory (device) | Firebase Crashlytics | > 200MB peak → P1 |

### Wave 1 Exit Criteria

```
□ > 95% crash-free over 48h
□ 0 P0 issues open
□ All testers successfully connected at least once
□ Kill switch tested on at least 3 devices
□ Metrics baseline captured (latency, battery, memory) for future comparison
```

---

## 2. Canary Deployment Day

**Prerequisite**: Wave 4 beta complete, go/no-go gate passed

### Pre-Canary Checklist

```
□ New image built and pushed to registry: docker push anubis/api:v{VERSION}
□ docker-compose.canary.yml exists (1% traffic split configured)
□ Alertmanager PagerDuty integration tested (fire a test alert)
□ monitoring.staging.env configured with PAGERDUTY_SERVICE_KEY and PAGERDUTY_SUPPORT_SERVICE_KEY
□ On-call engineer assigned and briefed
□ Rollback drill completed in staging (.\scripts\rollout-rollback.ps1 -DryRun)
□ ANUBIS_ADMIN_TOKEN set in CI and on-call engineer environments
□ Error budget > 25% remaining (check rollout-status.ps1)
□ No ongoing P0/P1 incidents open
```

### Canary Deployment Steps

1. **Deploy canary (1%)**
   ```powershell
   .\scripts\rollout-canary.ps1 -ImageTag v{VERSION} -ObservationSeconds 600
   ```
   This script:
   - Captures pre-deploy baseline metrics
   - Pulls and deploys new image to canary replicas
   - Waits 10 minutes and evaluates SLO gates automatically
   - Rolls back automatically if gates fail

2. **Monitor in Grafana** (keep open during observation window)
   - Watch "Error Rate — Canary vs Stable" panel
   - Watch "Latency p95 — Canary vs Stable" panel
   - Watch Active Alerts panel

3. **Manual gate check** (supplement automatic gate)
   ```powershell
   .\scripts\rollout-status.ps1
   ```

4. **If canary passes** → proceed to 5%:
   ```powershell
   .\scripts\rollout-advance.ps1 -ImageTag v{VERSION} -Stage stage5pct
   ```

### Canary Rollback Trigger (manual)

If you observe any of the following, trigger rollback immediately without waiting for gates:
- P0 crash in Sentry with canary version tag
- Error rate > 5% for > 2 minutes
- Latency p99 > 1000ms for > 2 minutes
- Any security alert (failed auth spike, rate limit storm)

```powershell
.\scripts\rollout-rollback.ps1 -Reason "Describe what you saw"
```

### Alertmanager Support Routing Verification

Run after monitoring stack is up to verify support-critical routing labels and firing path:

```powershell
.\scripts\verify-support-alert-routing.ps1
```

Expected result:
- Script reports "Success: support critical alert is active in Alertmanager."
- Matched labels include `service=support` and `team=support_ops`.

---

## 3. Staged Rollout Gate Review

Run this checklist before advancing each rollout stage.

### Gate Review Template

```
Stage: [stage5pct / stage10pct / stage25pct / stage50pct / full]
Reviewer: [Name]
Date/Time: [UTC]

SLO Gate Results:
  Error rate (5m avg):      _____%   (threshold: ≤ 1.0%)
  Latency p95 (5m avg):     _____ms  (threshold: ≤ 200ms)
  Crash-free rate (24h):    _____%   (threshold: ≥ 99%)
  Active P0/P1 incidents:   _____    (threshold: 0)
  Error budget remaining:   _____%   (threshold: ≥ 25%)

Decision:  [ ] ADVANCE    [ ] HOLD    [ ] ROLLBACK

Advance command:
  .\scripts\rollout-advance.ps1 -ImageTag v{VERSION} -Stage {NEXT_STAGE}

Notes:
```

### Rollout Stage Timeline (typical)

| Stage | Traffic | Duration | Review Cadence |
|-------|---------|----------|----------------|
| Canary | 1% | 7 days | Daily |
| stage5pct | 5% | 7 days | Daily |
| stage10pct | 10% | 7 days | Daily |
| stage25pct | 25% | 7 days | Daily |
| stage50pct | 50% | 7 days | Daily |
| full | 100% | — | Weekly |

---

## 4. App Store Submission Day

### Pre-Submission (7 days before)

```
□ Security audit complete (no unresolved critical findings)
□ Privacy policy URL live on production domain
□ Terms of Service URL live on production domain
□ App screenshots taken on Pixel 6 (portrait) and 10" tablet (landscape)
□ Feature graphic (1024×500) created
□ Short description (80 chars max) approved
□ Full description (4000 chars max) localized for each Wave 1 country
□ Content rating questionnaire completed (PEGI / ESRB)
□ Data safety form completed (VPN data, account data, no ads)
□ Export compliance acknowledged (uses standard TLS encryption)
□ Target API level = 35 (Android 15) set in build.gradle.kts
□ Release APK built with production signing key (release keystore)
□ APK uploaded to internal testing track and smoke-tested
```

### Submission Steps

1. Open Google Play Console → Create new release → Production track
2. Upload signed AAB (preferred over APK for Play)
3. Complete all store listing fields per `app/store_submission.py` metadata
4. Complete Data safety section:
   - Data collected: Email address (required, app functionality)
   - Data shared: None
   - Security practices: Data encrypted in transit, data deletion available
5. Submit for review

### During Review (1-3 business days)

- Monitor Play Console for review status emails
- Do NOT submit another release during review
- Prepare launch post (blog, Reddit, Product Hunt) to go live same day as approval

### Post-Approval Steps

1. Note approval timestamp and Play Console URL
2. Set rollout percentage to 20% initially (Play Console built-in staged rollout)
3. Monitor Play Console → Android vitals for crash rate
4. Expand to 100% after 48h if crash rate < 1%
5. Post launch announcement

---

## 5. Public Launch Day

**Target**: Wave 1 countries (US, UK, AU, CA) on Play Store

### T-24h Checklist

```
□ Final production deployment complete (rollout at 100%, full stage)
□ promote-stable.ps1 run with current image tag
□ All Grafana dashboards set to auto-refresh 30s
□ On-call rotation active (L1 on standby)
□ Launch blog post drafted and ready to publish
□ Reddit posts (r/VPN, r/privacy, r/androidapps) drafted
□ Support email alias configured and monitored
□ Stripe webhook endpoint validated (POST /v1/billing/webhook/stripe returns 200)
□ Free plan activation tested end-to-end
□ Pro plan Stripe checkout flow tested in production (use test card)
```

### T-0 (Go Live)

1. Set Play Store rollout to 100%
2. Publish launch blog post
3. Post to Reddit/social media
4. Post in Slack #anubis-launch:
   > 🚀 AnubisShield VPN is live on the Play Store! [link]
   > Monitoring: [Grafana link] | On-call: @[name]

### T+1h, T+3h, T+6h, T+24h — Check Points

Run at each checkpoint:
```powershell
.\scripts\rollout-status.ps1
```

Verify:
- Error rate < 1%
- Latency p95 < 150ms
- No critical alerts firing
- Sentry crash-free rate > 99%
- Play Console crash rate < 1%

If any metric breaches threshold, follow runbook in `OPERATIONAL_RUNBOOKS.md` §1.

### Launch Day Incident Threshold

| Severity | Trigger | Action |
|----------|---------|--------|
| P0 | Crash-free < 95% OR API down | Halt Play Store rollout, page L2 on-call |
| P1 | Error rate > 5% for > 10min | L1 investigates, L2 notified |
| P2 | Latency p95 > 300ms for > 15min | L1 investigates |

---

## 6. High-Traffic Spike Response

### Detection

Prometheus alert: `RequestRateSpike` or `HighConcurrentSessions`

### Immediate Response (< 5 minutes)

1. Check current request rate:
   ```
   Grafana: "Request Rate & Error Rate" panel → is it sustained or a burst?
   ```

2. Check error rate is NOT spiking alongside traffic. If errors are low → healthy traffic.

3. If error rate IS rising:
   ```powershell
   # Check API container resource usage
   docker stats anubis-api --no-stream
   ```

4. If CPU > 90%:
   ```powershell
   # Scale API replicas (if using Docker Swarm or Compose scale)
   docker compose -f infra/docker/docker-compose.yml up -d --scale api=3
   ```

5. If DB connections exhausted:
   - Check pool utilization in Grafana "DB Connection Pool" panel
   - Increase `DATABASE_POOL_SIZE` environment variable and restart API
   - If still exhausted, check for runaway queries:
     ```sql
     SELECT pid, query, query_start, state
     FROM pg_stat_activity
     WHERE state = 'active'
     ORDER BY query_start ASC;
     ```

### If Traffic is DDoS/Abuse

1. Identify source IPs from API logs:
   ```powershell
   docker logs anubis-api --tail 500 | grep '"status":429'
   ```

2. Block at network level (Cloudflare / nginx upstream — not in app layer)

3. Check rate limit breach alert in Alertmanager (#alerts channel)

4. Raise admin incident:
   ```powershell
   $env:ANUBIS_ADMIN_TOKEN = "<token>"
   # Use POST /v1/admin/incidents via curl or Postman
   ```

---

## 7. Rollback Decision Criteria

Use this as a quick decision tree during any deployment.

```
Is the issue affecting > 1% of requests?
├── NO  → Monitor, keep observing
└── YES →
      Is it getting worse over 5 minutes?
      ├── NO  → Raise P2 incident, investigate root cause
      └── YES →
            Is error rate > 2% OR latency p95 > 250ms?
            ├── NO  → Raise P1, set 15-minute recovery timer
            └── YES → ROLLBACK IMMEDIATELY
                       .\scripts\rollout-rollback.ps1 -Reason "<description>"
```

### Rollback is ALWAYS preferred over:
- Leaving a broken canary live > 15 minutes
- Attempting hotfixes during a live incident (fix forward only after rollback stabilizes)
- Escalating to users without first attempting rollback

---

## 8. Daily Monitoring Checklist

Run every morning (< 10 minutes):

```powershell
.\scripts\rollout-status.ps1
```

Then review:

```
□ API and Control Plane: HEALTHY
□ Error rate (5m): < 1%
□ Latency p95 (5m): < 150ms
□ No critical alerts firing in Alertmanager
□ Error budget consumed: < 75%
□ Sentry: no new unresolved crash groups
□ Play Console: crash rate < 1%, ANR rate < 0.47%
□ Stripe: no failed webhook deliveries
□ DB connection pool: < 80%
□ Disk usage on hosts: < 85%
```

If any item fails → create admin incident and begin investigation.

Weekly (Monday):
```
□ Review last 7 days of Grafana error budget panel
□ Review any incidents closed last week (post-mortem complete?)
□ Review latency trends for regression
□ Review auth failure spike chart (security)
□ Update ROADMAP.md with any operational findings
```
