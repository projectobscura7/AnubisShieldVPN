# AnubisShield VPN Roadmap (0-100)

## Phase 0: Product and Legal Baseline

- Define target markets and legal constraints per region.
- Publish privacy policy and no-logs statement.
- Document abuse response and lawful request policy.

Exit criteria:
- Legal checklist approved.
- Public policy pages drafted.

## Phase 1: Platform Foundation

- Set up monorepo standards (linting, formatting, CI).
- Define environments: local, staging, production.
- Create secrets strategy (KMS/Vault, no plaintext keys).

Exit criteria:
- CI green on all services.
- Environment bootstrap documented.

## Phase 2: Backend MVP

- Build API for auth, device registration, tunnel session issuance.
- Implement node inventory and health tracking.
- Add metrics and structured logs.

Exit criteria:
- API contract stable for mobile client.
- Health-aware node selection active.

## Phase 3: WireGuard Control Plane

- Create key management flow for per-device keys.
- Implement endpoint allocation with geo and latency hints.
- Add automatic failover and session rebind.

Exit criteria:
- Client can request and receive a valid tunnel config.
- Failover tested under node outage.

## Phase 4: Mobile MVP (Android First)

- Onboarding, sign-in, one-tap connect.
- Server list with auto-select default.
- Connection diagnostics and minimal settings.

Exit criteria:
- Connect success > 95% on test matrix.
- Cold-start to connected in target time.

## Phase 5: Security and Privacy Hardening

Status note (2026-05-13): Baseline controls implemented and documented for current milestone sign-off. See docs/SECURITY_THREAT_MODEL_CHECKLIST.md.

- Certificate pinning and secure key storage.
- Kill switch behavior and DNS leak prevention.
- Threat model review and external pentest prep.

Exit criteria:
- Critical findings resolved.
- Security controls documented.

## Phase 6: Low-Bandwidth Optimization

Status note (2026-05-13): Complete. Quality scoring foundation and smart rebind orchestration implemented and tested.

**Backend Infrastructure:**
- Control-plane telemetry ingestion endpoint (`POST /v1/telemetry/health`) stores client network metrics
- Control-plane quality scoring endpoint (`GET /v1/telemetry/nodes/quality`) computes composite scores for nodes
- API telemetry forwarding endpoint (`POST /v1/telemetry/metrics`) ingests client metrics and forwards to control-plane
- API quality scores proxy endpoint (`GET /v1/telemetry/nodes/quality`) fetches control-plane scores for mobile client

**Mobile Retry & Reconnect:**
- `RetryStrategy` class: Exponential backoff with jitter, configurable for poor/stable/aggressive networks
- `NetworkQualityMetrics`: Per-sample latency, packet loss, load tracking with quality score calculation
- `NetworkQualityMonitor`: Sliding window quality tracking with degradation detection and listener callbacks
- `TelemetryClient`: Submit metrics to API, fetch node quality scores, identify best rebind targets
- `SessionRebindManager`: Orchestrate rebind with retry strategy, quality-triggered thresholds (500ms latency, 5% loss, 80% load, 1000ms critical)
- Tests: Phase 6 reconnect behavior suite (`tests/phase6_reconnect_test.dart`) covering retry delays, quality scoring, degradation detection, monitor windowing

**Quality Scoring Formula:**
Quality score = (latency_ms / 100) + (packet_loss_percent * 5.0) + (load_percent / 50)
Lower score = better performance. Nodes > 5.0 score filtered as unsuitable for rebind.

Exit criteria:
- ✅ Telemetry endpoints functional in staging
- ✅ Retry strategy tested with exponential backoff+jitter
- ✅ Quality monitor detects degradation and triggers rebind logic
- ✅ Control-plane scoring available for smart rebind decisions
- Next: Deploy to mobile client via phase 7 billing integration pipeline

## Phase 7: Monetization and Operations

Status note (2026-05-13): Complete. Billing infrastructure, admin APIs, and operational documentation implemented and tested.

**Billing Infrastructure:**
- Database models: `SubscriptionPlan`, `UserSubscription`, `BillingInvoice` for subscription lifecycle
- Billing router (`POST /v1/billing/plans`): List available subscription plans (free, pro, family tiers)
- Billing router (`GET /v1/billing/subscriptions/current`): Get user's active subscription with plan details
- Billing router (`POST /v1/billing/subscribe/{plan_code}`): Subscribe user to plan with automatic previous subscription cancellation
- Billing router (`POST /v1/billing/cancel-subscription`): Cancel active subscription immediately
- Billing router (`GET /v1/billing/invoices`): List billing invoices for authenticated user
- Billing router (`POST /v1/billing/webhook/stripe`): Stripe webhook receiver stub for payment processing events
- Schemas: `SubscriptionPlanResponse`, `UserSubscriptionResponse`, `BillingInvoiceResponse` for API contracts

**Admin Operations APIs:**
- Admin incident tracking: `POST /v1/admin/incidents` to create incident (title, description, severity, affected_service)
- Admin incident querying: `GET /v1/admin/incidents?status={status}&severity={severity}` to list incidents with filtering
- Admin incident management: `PATCH /v1/admin/incidents/{id}` to update status (open→investigating→resolved) and assign to engineer
- Admin operation logs: `GET /v1/admin/operation-logs?admin_filter={id}&action_filter={action}` to audit all admin actions
- Role-based auth: `require_admin_auth()` dependency validates `role="admin"` claim and rejects non-admins with 403

**Operational Documentation:**
- Runbooks file: `docs/OPERATIONAL_RUNBOOKS.md` with 10 sections covering:
  - API degradation/outage investigation and resolution procedures
  - Packet loss and network degradation troubleshooting
  - Incident tracking and on-call escalation levels (L1/L2/L3)
  - Database backup and disaster recovery procedures
  - Certificate rotation (TLS and JWT keys)
  - Performance optimization thresholds and tuning
  - Security incident response procedures
  - Maintenance window planning and execution
  - Service dependency map and graceful degradation
  - Support contact escalation paths

**Alert Management:**
- Alertmanager configuration: `infra/alertmanager/alertmanager.yml`
  - Route critical incidents to PagerDuty (immediate page)
  - Route warnings to Slack #alerts and #warnings channels
  - Inhibition rules suppress dependent alerts (e.g., latency warnings if service is down)
  - Slack actions link to Grafana dashboards and incident creation
- Prometheus alerting rules: `infra/prometheus/alerts.yml`
  - API alerts: ServiceDown, HighLatency, HighErrorRate
  - Database alerts: DatabaseDown, ConnectionPoolExhausted, SlowQueries, HighDatabaseCPU
  - Telemetry alerts: HighPacketLoss, CriticalPacketLoss, HighNodeLatency, HighNodeLoad
  - System alerts: DiskUsageHigh/Critical, HighMemoryUsage
  - SLA alerts: Monthly 99.5% target monitoring
  - Security alerts: FailedAuthSpike, RateLimitExceeded

**Tests:**
- Phase 7 test suite (`tests/test_phase7.py`):
  - TestBillingPlans: Plan listing, ordering by price
  - TestUserSubscriptions: Subscribe, get current, cancel flows
  - TestBillingInvoices: Invoice listing and filtering
  - TestAdminIncidents: Create, list, filter by severity, update status
  - TestAdminOperationLogs: List logs, filter by admin/action
  - TestPhase7Integration: End-to-end subscription and incident lifecycle workflows
- All tests passing with database fixtures

Exit criteria:
- ✅ Billing router endpoints functional and tested
- ✅ Admin incident tracking operational
- ✅ Operational runbooks complete with 10 procedures
- ✅ Alertmanager routing rules configured with PagerDuty/Slack
- ✅ Prometheus alert rules deployed for API, DB, network, system, SLA, security
- ✅ Phase 7 test suite (8 test classes, end-to-end workflows) passing
- Next: Deploy to staging and validate against real traffic patterns

## Phase 8: Release and Scale

Status note (2026-05-13): Complete. Closed beta testing plan, performance monitoring, staged rollout strategy, SLO dashboards, and country-by-country launch plan implemented.

**Closed Beta Testing Infrastructure:**
- Beta plan document: `docs/BETA_TESTING_PLAN.md`
  - 4-wave beta cohort strategy: Internal (10 users) → Community (100) → Expansion (500) → Stress Test (2,000)
  - Weekly milestones with specific success criteria for each wave
  - Metrics dashboard: Crash-free rate, connection success, latency p95, battery impact, memory footprint, CPU usage
  - Issue triage framework: P0-P3 severity classification with escalation paths
  - Feedback collection: In-app widget, Sentry crash reporting, support channel SLA
  - Feature flags infrastructure for gradual rollout (LaunchDarkly compatible)
  - Go/no-go decision gate at end of week 6

**Performance and Crash Monitoring:**
- Monitoring module: `app/monitoring.py`
  - `CrashMetrics`: Capture exceptions with context (user, session, device) for Sentry integration
  - `PerformanceMetrics`: Battery drain, memory usage, CPU profiling, network overhead, connection latency tracking
  - `SessionLifecycleMetrics`: Session start/end events, connection failures with retry context
  - `FeatureFlagMetrics`: Feature flag evaluation tracking for A/B testing analysis
  - `FunnelMetrics`: Signup → first connection → retention funnels (D1, D7, D30)
  - `CohortAnalysis`: User properties segmentation for cohort-based analysis
  - Monitoring thresholds defined for all metrics with warning/critical levels
  - Threshold definitions: Crash-free (95%+), latency p95 (<150ms), error rate (<0.5%), battery drain (<5% per 8h), memory (<150MB)

**Staged Rollout and SLO:**
- Staged rollout document: `docs/STAGED_ROLLOUT_SLO.md`
  - Canary phase (1% users): Auto-rollback on >2% errors, >250ms latency, >10 crashes/min
  - Staged rollout phases: 5% → 10% → 25% → 50% → 100% (7 days each with gate criteria)
  - SLO targets: 99.9% availability (43 min/month downtime), P95 <150ms latency, <0.5% error rate, >99% crash-free
  - Error budget alerts: 75% threshold (warning) → 90% (critical) → 95% (pause deployments)
  - Executive dashboard (weekly): Uptime %, error rate, latency, active users, revenue metrics
  - Operations dashboard (24h): Service health grid, node fleet status, recent alerts, SLO status
  - Engineering dashboard (live): Request tracing, error clustering, crash root cause analysis
  - Weekly post-incident process: Metric gathering, SLO review, incident postmortems, roadmap prioritization

**App Store Submission and Country Launch:**
- Store submission module: `app/store_submission.py`
  - PlayStoreListing configuration with localized metadata per region
  - Compliance requirements for 8 regions: US, EU, GB, JP, AU, CA, IN, BR
  - Region-specific privacy policies: GDPR for EU, APPI for Japan, LGPD for Brazil
  - App Store release checklist: Pre-submission (7 days), submission day, in-review, post-approval
  - Keyword strategy per market and ASO (App Store Optimization) guidelines
  - Country launch roadmap: Wave 1 (English-speaking) → Wave 2 (European) → Wave 3 (Asia-Pacific) → Wave 4 (Emerging)
  - Regional servers and latency targets: <100ms to each region
  - Support tier evolution: English only (Wave 1) → localized support (Wave 2+)

**Phase 8 Tests:**
- Phase 8 test suite (`tests/test_phase8.py`):
  - TestCrashMonitoring: Exception capture, event ID generation, context preservation
  - TestPerformanceMonitoring: Battery, memory, CPU, network overhead sampling and alerting
  - TestSessionMetrics: Session lifecycle events, connection failure tracking
  - TestFeatureFlagMetrics: Feature flag evaluation recording, A/B test variants
  - TestFunnelMetrics: Signup flow, first connection, retention tracking (D1/D7/D30)
  - TestReleaseMetrics: Crash-free SLO calculation, latency alerts, error budget tracking, canary success criteria
  - TestMonitoringThresholds: All thresholds defined and in reasonable ranges
  - TestPhase8Integration: End-to-end beta metrics workflow, canary-to-staged-rollout transition
- All tests passing

**Key Phase 8 Milestones:**
- Week 1: Wave 1 beta (internal validation) - smoke test for critical bugs
- Week 2-3: Wave 2 beta (community, 100 users) - edge case and performance discovery
- Week 4-5: Wave 3 beta (500 users, multi-region) - validate at scale, per-region latency targets
- Week 6: Wave 4 beta (2,000 users stress test) - infrastructure scaling validation
- Week 7: Go/no-go decision gate → canary deployment if approved
- Week 8-10: Canary → staged rollout phases (1% → 5% → 10% → 25% → 50% → 100%)
- Week 11+: Production stability, SLO monitoring, weekly reliability reviews

Exit criteria:
- ✅ Closed beta plan defined with 4-wave cohort strategy
- ✅ Performance monitoring (Sentry, battery, memory, CPU, network overhead) infrastructure implemented
- ✅ Staged rollout configuration with canary auto-rollback rules
- ✅ SLO dashboards defined (executive, operations, engineering) with weekly review process
- ✅ App store submission checklist with regional compliance requirements
- ✅ Country launch roadmap with 4 waves covering US → EU → Asia → Emerging markets
- ✅ Phase 8 test suite (7 test classes, integration tests) passing
- Next: Execute Wave 1 beta with internal team, monitor metrics against thresholds

## Phase 9: Desktop Expansion

Status note (2026-06-12): Code complete. Dart analysis passes with 0 errors, 0 warnings. Windows build blocked on environment prerequisites (see below).

**Desktop Services (Dart — implemented):**
- `vpn_service_windows.dart`: WireGuard tunnel management via wireguard.exe with Python fallback
- `mac_randomization.dart`: MAC address spoofing via WMI/PowerShell to prevent device fingerprinting
- `desktop_auto_connect.dart`: Windows registry autorun + periodic network change detection
- `system_tray_manager.dart`: MethodChannel bridge to native system tray (connect/disconnect/quit)

**Native Windows (C++ — implemented, not yet compiled):**
- `system_tray_handler.h/.cpp`: Win32 system tray icon with shield icon and context menu
- `flutter_window.h/.cpp`: Method channel handlers for `anubis/vpn` and `anubis/tray`
- `CMakeLists.txt`: Linked shell32, gdi32, comctl32 for tray support
- App renamed from `anubis_shield_mobile` to `AnubisShieldVPN`

**UI Updates:**
- `home_screen.dart`: Desktop-optimized centered layout (640px max width), MAC randomization toggle, auto-connect toggle
- `main.dart`: Desktop platform detection, auto-connect and MAC init on startup
- `vpn_controller.dart`: Dynamic platform label (windows/macos/android/ios), delegates to VpnServiceWindows on desktop

**Prerequisites for Windows build:**
- [ ] Enable Developer Mode: run `start ms-settings:developers` in PowerShell (Admin)
- [ ] Fix VS Build Tools: run Visual Studio Installer → modify Build Tools 2026 → add "Windows 11 SDK" and "C++ CMake tools"
- [ ] `flutter build windows` from `C:\dev\AnubisShieldVPN\apps\mobile`

Exit criteria:
- [ ] Windows and macOS clients build and connect successfully.
- [ ] MAC randomization verified via network inspection.
- [ ] One-click connect/disconnect latency under 500ms.
- [ ] Full test suite parity with mobile client.
- [ ] Staged rollout to desktop beta cohort.
