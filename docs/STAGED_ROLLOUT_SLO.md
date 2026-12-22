# Staged Rollout and SLO Configuration

## Staged Rollout Strategy

After successful closed beta, deploy to production through stages:

### Stage 1: Canary (2,000 users, 1 week)
**Goal**: Detect early issues with real traffic

```yaml
# config.yml
canary_config:
  enabled: true
  percentage: 1  # 1% of total users
  regions: ["us-east-1", "eu-west-1"]  # Start with 2 regions
  criteria:
    error_rate_threshold: 0.01  # Alert if > 1%
    latency_p95_threshold_ms: 150  # Alert if > 150ms
    crash_free_threshold: 0.99  # Alert if < 99%
  rollback_trigger:
    - error_rate > 0.02  # Auto-rollback if 2%+ errors
    - latency_p95 > 250  # Auto-rollback if p95 > 250ms
    - crashes > 10 per minute
```

**Canary Metrics Dashboard**:
- Real-time error rate vs baseline
- Latency distribution
- Crash spike detection
- Node capacity utilization
- Geographic distribution of traffic

**Canary Exit Criteria** (all must pass):
- Error rate: ≤ 1%
- P95 latency: ≤ 150ms
- Crash-free: ≥ 99%
- Infrastructure stable (no auto-scaling thrashing)
- Support tickets: < 5 per day
- User feedback: No showstoppers

### Stage 2: Staged Rollout (5-10%, 1 week)
**Goal**: Validate at 5% scale with all regions

```yaml
staged_rollout:
  phase_1:
    percentage: 5
    regions: ["*"]  # All regions
    duration_hours: 168
    success_criteria:
      error_rate: 0.01
      latency_p95: 150
      crash_free: 0.99
  
  phase_2:
    percentage: 10
    triggers:
      - phase_1 complete and success_criteria met
      - 0 critical incidents in phase_1
    duration_hours: 168
```

**Monitoring**:
- Separate dashboard for rollout metrics
- Alertmanager rules specific to rollout (higher sensitivity)
- Daily go/no-go decision gates
- Automated canary analysis (statistical significance testing)

### Stage 3: Full Production (100%, continuous)
**Goal**: Serve all users with high SLO

Once 10% rollout passes all criteria for 7 days:
- Increment to 25% → 50% → 100%
- Each stage: 7 days observation + no critical incidents
- Automatic rollback if 2 P1 incidents in any stage

# SLO Dashboard Definitions

## Tier 1: Executive Dashboard (Weekly Review)

```
# Top-level health indicators

┌─────────────────────────────────┐
│ AnubisShield VPN - Weekly Health│
│ Week of May 13-19, 2026         │
├─────────────────────────────────┤
│ Uptime:  99.97%  ✅             │
│ Errors:  0.08%   ✅             │
│ Latency: 67ms p50, 98ms p95 ✅  │
│ Users:   12,453  📈             │
│                                 │
│ On-Call Incidents: 1 P2        │
│  - High packet loss (resolved)  │
└─────────────────────────────────┘

# Revenue & Economics

┌─────────────────────────────────┐
│ Active Subscriptions: 3,421 pro │
│ MRR: $34,210                    │
│ Customer Acquisition Cost: $8   │
│ LTV (12-month): $97             │
│ Churn Rate: 2.1%                │
└─────────────────────────────────┘

# Geographic Health Map

US-East    EU-West    Asia-Pacific
99.98% ✅   99.95% ✅   99.92% ⚠️
 78ms      102ms       145ms
```

## Tier 2: Operations Dashboard (24h View)

Focus: Core service metrics for on-call engineer

```
# Service Health Grid

┌─────────────┬──────┬──────┬─────────────┐
│ Service     │ 99th │ Err% │ Instances   │
├─────────────┼──────┼──────┼─────────────┤
│ API         │ 250ms│ 0.1% │ 12/12 ✅   │
│ Auth        │ 120ms│ 0.05%│ 4/4 ✅     │
│ Sessions    │ 180ms│ 0.15%│ 8/8 ✅     │
│ DB (Primary)│ 50ms │ 0%   │ UP ✅      │
│ DB (Cache)  │ 5ms  │ 0%   │ UP ✅      │
│ Wg-ctl-pane │ 200ms│ 0%   │ 4/4 ✅     │
└─────────────┴──────┴──────┴─────────────┘

# Node Fleet Status

US-East-1: 4/4 nodes, 1,847 sessions, 65% cap, latency 72ms
US-West-1: 2/2 nodes, 934 sessions, 48% cap, latency 89ms
EU-West-1: 3/3 nodes, 1,203 sessions, 52% cap, latency 94ms
Asia-Pac-1: 2/2 nodes, 987 sessions, 41% cap, latency 156ms

# Recent Alerts

⚠️  2026-05-19 14:23 - High packet loss in AP-1 (5%), auto-rebind in progress
ℹ️  2026-05-19 12:01 - Canary deployment to 2% complete, 0 errors
✅ 2026-05-19 10:00 - DB backup completed successfully
```

## Tier 3: Engineering Dashboard (Deep Diagnostics)

Detailed traces, logs, profiling data for debugging

```
# Request Tracing Example

Request ID: req-xyz-123
User ID: user-456
Session ID: sess-789
Timeline:
  14:23:45.100 - Auth request received (US-East API)
  14:23:45.150 - Password validation (50ms)
  14:23:45.155 - JWT issued
  14:23:45.200 - Session creation in DB (45ms)
  14:23:45.210 - Node allocation (10ms, assigned us-east-1-node-2)
  14:23:45.300 - WireGuard config sent (90ms total latency)

# Error Clustering

Error: "tls_handshake_timeout" (12 occurrences in past 1h)
  Affected users: [user-123, user-456, user-789]
  Affected endpoint: us-west-1-node-1
  Root cause: High latency (250ms+) + packet loss (2%)
  Impact: 12 failed connections, auto-recovered
  Recommendation: Check node-1 network path, consider draining

# Deployment Validation

Canary: req-v1.2.3 → 123 deployments
  Error rate: baseline 0.08%, canary 0.09% (no stat significance)
  Latency: baseline 95ms p95, canary 98ms p95 (< 5% increase, acceptable)
  Crashes: 0 new crash patterns
  Decision: PROMOTE to stage 2 ✅
```

# SLO Targets and Error Budgets

## Service Level Objectives

| Metric | SLO | Error Budget/Month |
|--------|-----|-------------------|
| Availability | 99.9% | 43 min downtime |
| API Latency (p95) | < 150ms | 43 min > 150ms |
| Error Rate | < 0.5% | 14h of errors |
| Crash-Free Rate | > 99% | 72min/month crashes |

## Error Budget Alerts

When error budget runs low, escalate:

```yaml
error_budget_alerts:
  availability:
    - 75% consumed: warning, engineering all-hands optional
    - 90% consumed: critical, all-hands required
    - 95% consumed: shutdown new feature deployments
  
  latency:
    - 75% consumed: prep rollback
    - 90% consumed: rollback last deployment
  
  error_rate:
    - 75% consumed: stop traffic shift
    - 90% consumed: rollback canary
```

# Post-Launch Optimization Loop

Weekly operations review:

1. **Monday 9am**: Gather metrics from past week
2. **Monday 10am**: SLO review with ops + engineering lead
3. **Monday 11am**: Incident review (postmortems for P1/P2)
4. **Monday 1pm**: Roadmap prioritization (bugs vs features based on error budget)
5. **Friday 4pm**: Performance review (latency trends, new top errors)

### Example: Weekly Review Output

```
Week of May 13-19:

✅ Objectives Met
- Maintained 99.97% availability (target 99.9%)
- P95 latency 98ms (target 150ms)
- 0 critical incidents
- Error budget: 2% consumed, well below threshold

⚠️ Watch List
- Packet loss spike in AP-1 on May 15 (resolved by afternoon)
- One user reported 30% battery drain (isolated device issue)
- 2 DNS leak reports (DNS fix in review, deploying next week)

🔧 Optimizations Planned
- Database index on user_subscriptions.plan_id (latency -12ms expected)
- WireGuard kernel module upgrade on 2 nodes (improve throughput)
- Cache TTL optimization for node list (reduce 20% of DB queries)

📊 Trending
- DAU: 12,200 → 12,450 (+2%)
- Crash-free: 99.98% (⬆️ +0.05% from previous week)
- NPS: 52 (survey of 100 beta users)
```

# Launch Communication Plan

## Phases of Communication

### Phase 1: Beta Graduation (1 week before launch)
- In-app notification: "Thank you for beta, we're going live!"
- Email: Beta users get 1 year pro subscription as thank you
- Social: Announcement on Twitter, community forums

### Phase 2: Launch Day
- App store listing goes live
- Press release: "AnubisShield VPN launches with privacy-first architecture"
- Launch blog post detailing technical architecture
- AMA (Ask Me Anything) on Reddit /r/privacy

### Phase 3: First Week
- Daily monitoring of app store reviews (respond to feedback)
- Weekly blog posts: "Week 1 by the numbers", performance stats
- Support ticket volume tracking (SLA: respond within 2h)

### Phase 4: Month 1 Optimization
- Publish case studies: "How we scale VPN to 10K users"
- Security blog: "Our approach to preventing DNS leaks"
- Performance blog: "Why our latency is <100ms"
