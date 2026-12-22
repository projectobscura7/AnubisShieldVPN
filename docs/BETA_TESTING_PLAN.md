"""
Phase 8 Closed Beta Testing Plan
Version 1.0 | May 13, 2026

This document defines the structure, metrics, and rollout strategy for AnubisShield VPN's closed beta phase.
"""

# Closed Beta Objectives

The closed beta phase serves 4 critical functions:

1. **Stability Validation**: Verify 99.5% uptime and <100ms p95 latency under real-world user load
2. **Security Testing**: Detect vulnerabilities, auth bypass attempts, data leaks before public launch
3. **Performance Profiling**: Measure battery drain, network overhead, CPU usage patterns
4. **User Feedback**: Gather usability improvements, feature requests, pain points

# Beta Cohort Structure

## Cohort Sizing and Phases

Beta is split into 4 waves with increasing size and geographic diversity:

### Wave 1: Internal Validation (Week 1)
- **Size**: 10 users (engineering + product team)
- **Duration**: 1 week
- **Goal**: Basic functionality smoke test
- **Metrics to Track**:
  - Crash-free rate (target: >95%)
  - Successful connection rate (target: >95%)
  - Average session duration (target: >5 min)
- **Exit Criteria**: No critical bugs, health check passing

### Wave 2: Trusted Community (Week 2-3)
- **Size**: 100 users (VPN enthusiasts, security researchers)
- **Duration**: 2 weeks
- **Goal**: Find edge cases and performance issues
- **Recruitment**: GitHub issues, security forums, referrals
- **Metrics**:
  - Crash-free rate (target: >98%)
  - Connection success rate (target: >98%)
  - Support ticket volume (target: <10% of users/day)
  - Unique errors encountered (track in Sentry)
- **Exit Criteria**: No new crash patterns, <2% error rate

### Wave 3: Expansion (Week 4-5)
- **Size**: 500 users (geographic expansion: US, EU, Asia-Pacific)
- **Duration**: 2 weeks
- **Goal**: Test at scale, multi-region performance
- **Features**: In-app feedback, beta feature flags
- **Metrics**:
  - Regional latency p95 (target: <100ms per region)
  - Crash-free rate (target: >99%)
  - Battery impact (target: <5% battery drain per 8 hours VPN use)
  - Memory footprint (target: <150MB peak)
- **Exit Criteria**: Meets all Phase 4 performance targets

### Wave 4: Stress Test (Week 6)
- **Size**: 2,000 users
- **Duration**: 1 week (intense)
- **Goal**: Validate infrastructure under production-like load
- **Concurrent users target**: 500+
- **Metrics**:
  - Node saturation monitoring (target: <80% capacity)
  - API response latency (target: p99 < 500ms)
  - Database connection pool (target: <70% utilization)
  - Cost per user (track infrastructure spend)
- **Exit Criteria**: System handles 2K users without degradation

# Beta User Selection Criteria

## Inclusion Criteria

- 18+ years old (or parental consent)
- Technical literacy (can follow setup instructions, report bugs meaningfully)
- Daily or near-daily internet usage
- Geographic diversity (ensure regional representation)
- Device diversity (multiple Android OS versions, different OEMs)

## Exclusion Criteria

- Known security researchers probing for exploits (defer to security audit phase)
- Users from embargoed countries per US export controls
- Accounts < 1 month old on communication platforms
- Known accounts with history of platform abuse

# Metrics and Monitoring

## Core Metrics (Daily Dashboard)

All metrics tracked in Grafana with 24h rolling window:

| Metric | Target | Alert Threshold | Owner |
|--------|--------|-----------------|-------|
| Crash-Free Rate | 99%+ | <98% | Mobile |
| Connection Success Rate | 99%+ | <98% | Backend |
| P95 Latency | <100ms | >150ms | Infra |
| P99 Error Rate | <1% | >2% | Backend |
| Battery Impact (8h) | <5% | >8% | Mobile |
| Memory Peak | <150MB | >200MB | Mobile |
| CPU Usage Peak | <25% | >35% | Mobile |
| Network Overhead | <10% | >15% | Backend |

## Data Collection Points

### Client-Side (Mobile)
- Session start/end timestamps
- Connection state transitions with reason
- Crash stack traces (sent via background service)
- Battery readings at 5-minute intervals
- Network interface stats (throughput, latency probes)
- UI interaction analytics (feature usage patterns)

### Server-Side (Backend)
- VPN session lifecycle events
- Auth success/failure with classification
- TLS handshake metrics
- Database query performance percentiles
- Rate limiter activation events
- Node capacity and saturation levels

### Network (Observability)
- Prometheus metrics from all services
- Alertmanager firing rules and severity
- Error logs indexed in centralized logging (ELK or similar)

## Feedback Collection

### In-App Feedback Widget
- Triggered on session end (optional survey)
- Quick reaction (🙂 😐 😞)
- If negative: structured feedback form
- Submissions sent to feedback@anubisshield.dev

### Support Channel
- Dedicated beta Slack/Discord: #anubis-beta
- Response SLA: <2 hours for critical issues
- Weekly sync call with selected beta users

### Automated Feedback
- Sentry: Crash and error reporting
- Mixpanel or Amplitude: Event tracking and funnel analysis
- Crash analysis reports generated daily

# Beta Feature Flags

Use feature flags to selectively enable features and gather signal:

```python
# Example: Gradual traffic shifting
BETA_FEATURES = {
    "aggressive_rebind": {
        "enabled_for": ["beta_power_users"],
        "percentage_rollout": 0.1,  # 10% initially
    },
    "new_ui": {
        "enabled_for": ["all_beta"],
        "variants": ["control", "variant_a", "variant_b"],
    },
    "local_dns_cache": {
        "enabled_for": ["asia_pacific_beta"],
        "percentage_rollout": 0.5,
    },
}
```

# Issue Triage and Severity Classification

## Severity Levels

**P0 (Drop Everything)**
- Complete app crash on launch
- Auth completely broken (0% login success)
- Data leak (encryption bypass)
- Service down (all nodes unreachable)
- Response: 30 minutes fix/workaround, escalate to CEO

**P1 (Next 4 Hours)**
- Crash on specific user action
- Connection fails for >50% of users in region
- Memory leak causes app hang
- >50% error rate on specific endpoint
- Response: Debug, post hotfix, message users

**P2 (Next Day)**
- Crash on less common action
- Performance degradation (p95 > 150ms)
- <5% error rate, specific to subset of users
- Minor UI issues
- Response: Include in next build, monitor for workarounds

**P3 (Backlog)**
- Documentation issues
- UX improvements (non-critical)
- Feature requests
- Response: Triage for post-launch

## Triage Process

1. **Report Submitted** → Auto-assign to on-call engineer
2. **Severity Assessment** → Review metrics, user impact, reproducibility
3. **Classification** → Assign P0-P3
4. **Escalation** → P0 → Engineering Lead → CTO; P1 → Engineering Lead
5. **Resolution** → Deploy hotfix, notify users, post-mortem
6. **Verification** → Beta user confirms fix works

# Beta Testing Milestones

| Week | Wave | Cohort Size | Focus | Success Criteria |
|------|------|------------|-------|-----------------|
| 1 | 1 | 10 | Smoke test | No critical bugs |
| 2-3 | 2 | 100 | Edge cases | 98% crash-free |
| 4-5 | 3 | 500 | Multi-region | Phase 4 targets met |
| 6 | 4 | 2000 | Stress | Handles load |
| 7 | Beta Validation | All | Go/no-go decision | Ready for store launch |

# Go/No-Go Decision Gate (End of Week 6)

Proceed to public launch if:

- [ ] Crash-free rate: 99%+ for 3 consecutive days
- [ ] Connection success: 99%+ sustained
- [ ] P95 latency: <100ms in all regions
- [ ] Security audit: 0 critical vulnerabilities
- [ ] Support ticket resolution: 100% within 24h
- [ ] No show-stopper bugs in final wave
- [ ] User feedback: NPS > 40 (detractors < 20%)

Defer to extended beta or cancel if:
- Any P0 issue unresolved after 24 hours
- Security audit reveals data leak
- Infrastructure unable to scale (>2000 concurrent users causes service degradation)
- NPS < 20 or >50% detractors

# Post-Beta Handoff

Upon exit from beta:

1. **Data Sanitization**: Delete all beta user data or ask permission for retention
2. **Artifact Archival**: Store crash logs, metrics, user feedback for post-launch analysis
3. **Thank You**: Send beta users lifetime pro subscription (or store credit)
4. **Public Comms**: Announce launch date and thank beta community
5. **Runbook Update**: Incorporate beta learnings into operational runbooks
6. **Incident Postmortems**: Document and resolve all P1+ incidents
7. **Monitoring Baseline**: Establish SLOs based on beta performance

---

**Next Steps**:
1. Prepare beta invitation emails and NDA documents
2. Set up Sentry, Mixpanel, and feature flag service (LaunchDarkly)
3. Configure Grafana beta dashboard with core metrics
4. Brief support team on beta support SLA and issue triage
5. Schedule kick-off meeting with Wave 1 beta testers
