# Operational Runbooks - Anubis Shield VPN

## Overview

This document defines incident response procedures, escalation paths, and troubleshooting guides for production operations.

## 1. API Service Degradation / Outage

### Detection
- **Metric**: API health endpoint returns status != "ok" OR response time > 5s
- **Alert**: Prometheus alert triggers on `http_request_duration_seconds > 5`
- **Escalation Severity**: Warning (response > 2s), Critical (response > 5s or health fails)

### Investigation Steps

1. **Check service health**:
   ```bash
   curl -s http://api:8000/v1/health | jq .
   curl -s http://control-plane:8001/v1/health | jq .
   ```

2. **Check database connectivity**:
   ```bash
   # From API container
   docker-exec anubis-api-1 /bin/bash
   python -c "import asyncpg; print('DB OK')" 2>&1
   ```

3. **Check resource utilization**:
   - CPU: `docker stats anubis-api-1 --no-stream | grep CPU`
   - Memory: `docker stats anubis-api-1 --no-stream | grep MEM`
   - Disk: `df -h /`

4. **Check recent logs**:
   ```bash
   docker logs -f anubis-api-1 --tail=100
   docker logs -f anubis-control-plane-1 --tail=100
   ```

### Resolution Procedures

**Scenario: High Latency (2-5 seconds)**
- Step 1: Check database query performance
  - Look for slow queries in logs: `grep "duration="` in logs
  - If > 1 query taking > 1s, investigate that endpoint
  
- Step 2: If database looks OK, check rate limiting
  - API may be throttling requests
  - Verify rate limits aren't too aggressive: `config.py` settings
  
- Step 3: Restart single container if no obvious cause
  ```bash
  docker-compose restart api
  ```

**Scenario: Complete Outage (health fails)**
- Step 1: Check if service crashed
  ```bash
  docker-compose ps
  # Look for "Exit" status
  ```
  
- Step 2: If exited, check crash logs
  ```bash
  docker logs anubis-api-1 | tail -50
  # Look for exceptions, import errors, config issues
  ```
  
- Step 3: If logs show config error, fix config and restart
  ```bash
  # Fix config.py or environment variables
  docker-compose restart api
  ```
  
- Step 4: If still failing, escalate to on-call engineer for debugging

**Scenario: Database Connection Failure**
- Connection timeout errors in logs
  
- Step 1: Verify database is up
  ```bash
  docker exec anubis-postgres-1 pg_isready
  # Should return "accepting connections"
  ```
  
- Step 2: If down, restart database
  ```bash
  docker-compose restart postgres
  wait 30 seconds for startup
  docker-compose restart api
  ```
  
- Step 3: If still failing, check if postgres data is corrupted
  ```bash
  # Back up data
  docker exec anubis-postgres-1 pg_dump > backup.sql
  # Recreate
  docker-compose down -v
  docker-compose up -d
  # Restore from backup if needed
  ```

### Escalation Criteria

- **P1 (Immediate, All-Hands)**: API completely down > 5 minutes
- **P2 (30 min response)**: API degraded (>2s latency) > 10 minutes
- **P3 (1 hour response)**: API slow (>1s) but functional

### Post-Incident

1. Check `docker logs` for root cause
2. File incident in admin console: `/v1/admin/incidents`
3. Add logs/details to incident ticket
4. Create follow-up task for permanent fix (if not obvious)
5. Update this runbook if procedure was ineffective

---

## 2. High Packet Loss / Network Degradation

### Detection
- **Metric**: Telemetry reports packet_loss_percent > 5%
- **Alert**: Mobile clients report in quality metrics
- **User Impact**: VPN feels unreliable, frequent reconnects

### Investigation Steps

1. **Identify affected region**:
   - Admin console: `/v1/admin/incidents` → create incident
   - Check which nodes are reporting high loss
   ```bash
   curl http://api:8000/v1/telemetry/nodes/quality | jq '.[] | select(.avg_packet_loss_percent > 5)'
   ```

2. **Check node status**:
   - SSH into affected node's wireguard endpoint
   - Check if interface is up: `ip link show`
   - Check if actively forwarding: `cat /proc/net/snmp | grep Ip`

3. **Check network path**:
   - Run traceroute from node to internet backbone
   - Look for hops with >2% loss
   - Identify if issue is within our data center or upstream

4. **Check node resource usage**:
   - CPU: `top` on node
   - Memory: `free -h`
   - Network interface drops: `ethtool -S eth0` or `ip -s link show eth0`

### Resolution Procedures

**Scenario: Single Region High Loss**
- Likely: Issue with that node's network path or hardware

- Step 1: Failover clients to different region
  - Mobile app auto-rebinds to best quality node
  - Or manually rebind in app settings
  
- Step 2: Investigate the node
  - Check network interface: `ethtool -S eth0`
  - If RX drops / errors are high, likely HW issue
  - Reboot node: `sudo reboot`
  
- Step 3: Monitor recovery
  - After reboot, check packet loss drops below 1%
  - If not, node may need hardware replacement

**Scenario: All Regions High Loss**
- Likely: ISP or backbone issue

- Step 1: Check ISP status
  - Contact ISP support
  - Check ISP status page for maintenance windows
  
- Step 2: Monitor external network health
  - Check major route availability
  - May be temporary BGP rerouting
  
- Step 3: Create P2 incident
  ```bash
  POST /v1/admin/incidents
  {
    "title": "ISP/Backbone High Packet Loss",
    "severity": "warning",
    "affected_service": "all_nodes"
  }
  ```
  
- Step 4: Set SLA exception
  - This is external and beyond our control
  - Communicate to customers about degradation

### Escalation Criteria

- **P1**: >10% loss, affecting all regions, > 5 minutes
- **P2**: >5% loss in single region, > 10 minutes
- **P3**: <2% loss, episodic

---

## 3. Incident Tracking and On-Call

### Creating Incidents

All major operational issues should be tracked in the incident system:

```bash
# Via API
curl -X POST http://api:8000/v1/admin/incidents \
  -H "Authorization: Bearer <ADMIN_TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{
    "title": "Database Connection Pool Exhausted",
    "description": "All 20 connections in use, new queries queued",
    "severity": "critical",
    "affected_service": "api"
  }'
```

### On-Call Escalation

1. **L1 Support**: Monitor metrics, alerts
   - Response time: 15 min
   - Can: Acknowledge incidents, basic troubleshooting, restart services
   - Cannot: Code changes, data modifications

2. **L2 Engineering**: Incident investigation
   - Response time: 30 min (weekday), 1 hour (weekend)
   - Can: Full access, debugging, temporary fixes
   - Cannot: Permanent production changes without review

3. **L3 Leadership**: Critical escalations
   - Response time: Immediate (page)
   - Can: Any action needed for recovery
   - Must: Post-incident review after recovery

### Incident Communication

1. Create incident ticket immediately
2. Mark as `investigating` when response starts
3. Provide status updates every 15 min during active incident
4. Mark as `resolved` once fix is deployed
5. Schedule post-incident review (debrief within 24h)

### Launch Comms Matrix

Use this during Wave 1 beta, canary, and public launch so support, engineering, and leadership all see the same status:

| Audience | Channel | Owner | Update Cadence | Notes |
|----------|---------|-------|----------------|-------|
| On-call engineering | Slack incident channel | L1/L2 responder | Immediate on alert, then every 15 min | Primary technical coordination channel |
| Support team | Support email alias and support queue | Support lead | Immediate on customer impact, then every 30 min | Use for customer-facing status and FAQ updates |
| Leadership | Dedicated escalation thread or group DM | Incident commander | At severity changes and major milestones | Include ETA, blast radius, and decision requests |
| Public status | Status page incident entry | Incident commander | At incident start, major changes, and resolution | Mirror only verified facts |

### Support Briefing

Before launch, make sure the support team has the following:

1. The support email alias and where it is monitored.
2. The top user-facing issues to expect during launch week.
3. The exact escalation path for billing, auth, VPN connection, and app store issues.
4. The ticket fields that matter most for triage: email, app version, device ID, session ID, request ID, category, and message.
5. The response language to use for acknowledgements, degraded service updates, and resolution notices.

Suggested first-response template:

> Thanks for reporting this. We’ve received your ticket and are investigating. If you can, please include your app version, device model, and the approximate time the issue occurred.

Suggested status-update template:

> We identified the issue and are working on a fix. Current impact: [brief summary]. Next update: [time].

Suggested resolution template:

> The issue is resolved. Please retry the action and let us know if you still see any problems.

---

## 4. Backup and Disaster Recovery

### Daily Backup Schedule

**Automated (5am UTC)**:
- PostgreSQL dump to S3: `s3://backups/anubis-prod-{DATE}.sql.gz`
- WireGuard configs backed up (encrypted)
- Configuration files versioned in git

For local and staging recovery drills, use:
- `scripts/backup-database.ps1` to create a timestamped SQL dump under `backups/`
- `scripts/restore-database.ps1 -BackupFile <path>` to restore a saved dump into the compose database

### Restore Procedure

**If database is corrupted**:

1. Get latest backup:
   ```bash
   aws s3 cp s3://backups/anubis-prod-latest.sql.gz ./
   gunzip anubis-prod-latest.sql.gz
   ```

2. Stop API to prevent writes:
   ```bash
   docker-compose down api
   ```

3. Restore to new database instance:
   ```bash
   docker exec anubis-postgres-1 psql < anubis-prod-latest.sql
   ```

4. Restart API:
   ```bash
   docker-compose up -d api
   ```

5. Verify health:
   ```bash
   curl http://api:8000/v1/health
   ```

For a local compose-based restore drill, run `scripts/restore-database.ps1` after stopping API writes.

---

## 5. Certificate Rotation

### TLS Certificates (every 90 days)

1. Monitor expiry: Check cert: `openssl x509 -in cert.pem -noout -dates`

2. Renew via Let's Encrypt:
   ```bash
   certbot renew --force-renewal
   ```

3. Copy to nodes:
   ```bash
   scp /etc/letsencrypt/live/api.anubisshield.com/fullchain.pem \
     root@api-node:/etc/wireguard/
   ```

4. Restart WireGuard on nodes:
   ```bash
   systemctl restart wireguard@wg0
   ```

### JWT Signing Keys (when rotating)

1. Add new key to `SIGNING_KEYS` in config
2. Keep old key in chain for 30 days (for token validation)
3. Update signing preference to new key
4. After 30 days, remove old key from chain

---

## 6. Performance Optimization

### If API CPU > 80%

1. Check if spike or sustained
2. Look at query logs: `grep "duration=" logs | sort -t= -k2 -rn | head -5`
3. Identify slow endpoint
4. Options:
   - Add database index
   - Add query caching
   - Increase API instance count

### If Database CPU > 80%

1. Check for table scans: `SELECT * FROM pg_stat_statements ORDER BY mean_exec_time DESC LIMIT 5;`
2. Missing indexes are common cause
3. Create index: `CREATE INDEX idx_name ON table (column);`
4. If storage is bottleneck, add disk space or archive old data

### Memory Usage Warnings

- API process > 500MB: Possible memory leak
  - Restart container: `docker-compose restart api`
  - If repeats, profile with `tracemalloc` (Python)
  
- Database > 2GB: Normal for active workload
  - If continues growing, investigate long-running queries
  - Query: `SELECT * FROM pg_stat_activity WHERE state != 'idle';`

---

## 7. Security Incidents

### Detected Breach / Unauthorized Access

1. **Immediate**:
   - Revoke all active JWT keys
   - Revoke all user sessions
   - Block suspicious IP addresses
   - Enable audit logging

2. **Investigation**:
   - Collect logs from past 7 days
   - Identify what data was accessed
   - Check for data exfiltration

3. **Communication**:
   - Notify legal/compliance
   - Prepare customer notification
   - File incident report

### Password Compromise

1. Force password reset for affected user:
   ```bash
   # Database
   UPDATE users SET password_hash = NULL WHERE email = 'user@example.com';
   # User must reset on next login
   ```

2. Revoke all active sessions for that user

3. Monitor account for suspicious activity

---

## 8. Maintenance Windows

### Planned Maintenance Template

**Announcement** (48 hours before):
- Scope: What systems affected
- Duration: Estimated downtime
- Window: Start and end time (UTC)
- Mitigation: What users should expect

**During Maintenance**:
- Update incident status every 15 min
- Have rollback plan ready
- Keep communication open

**Post-Maintenance**:
- Verify all systems operational
- Test critical flows
- Close incident
- Send summary to users

### Example: Database Migration

```bash
# 1. Backup current database
docker exec anubis-postgres-1 pg_dump > backup.sql

# 2. Apply migrations
docker-compose run api alembic upgrade head

# 3. Test critical paths
curl http://api:8000/v1/health

# 4. Monitor for errors (30 min)
docker logs -f anubis-api-1

# 5. Announce completion
```

---

## 9. Service Dependencies

### Critical Path

API → PostgreSQL → WireGuard Control Plane ← Mobile App

### Dependency Status

| Service | Role | SLA | Alert On |
|---------|------|-----|----------|
| PostgreSQL | Core data store | 99.5% | Down / 100% CPU |
| Redis | Session cache (optional) | Best effort | Down |
| WireGuard Control Plane | Endpoint management | 99.9% | Down / High latency |
| Mobile App | Client | N/A | N/A |

### Graceful Degradation

- If Redis down: Use in-memory session cache (performance impact)
- If Control Plane down: Existing sessions work, new sessions fail
- If API down: All operations fail, customers get error

---

## 10. Support Contacts

### Escalation

- **L1 Support**: monitoring-alerts@anubisshield.dev (auto-page on P1)
- **L2 Engineering**: engineering-on-call@anubisshield.dev (30 min response)
- **L3 Leadership**: leadership@anubisshield.dev (critical only)

### External Contacts

- **ISP Support**: [ISP account manager number]
- **Cloud Provider**: [AWS/GCP support account]
- **Security**: security@anubisshield.dev

---

---

## 11. Secrets Management

### Secret Inventory

| Secret | Storage | Rotation Cadence |
|--------|---------|-----------------|
| `ANUBIS_POSTGRES_PASSWORD` | Windows User-scope env var; `POSTGRES_PASSWORD` in `infra/docker/env/staging.env` | Quarterly |
| `JWT_SECRET_KEY` | Windows User-scope env var; `JWT_SECRET_KEY` in `infra/docker/env/staging.env` | Quarterly or after any suspected compromise |
| `ANUBIS_ADMIN_TOKEN` | Windows User-scope env var | Monthly or after personnel changes |
| `GRAFANA_ADMIN_PASSWORD` | Docker Compose env; `infra/docker/env/` files | Quarterly |

### Loading Secrets in PowerShell (dev/ops)

```powershell
# Load all AnubisShield env vars from User scope into current session
foreach ($key in @("ANUBIS_POSTGRES_PASSWORD","JWT_SECRET_KEY","ANUBIS_ADMIN_TOKEN")) {
    $val = [System.Environment]::GetEnvironmentVariable($key, "User")
    if ($val) { [System.Environment]::SetEnvironmentVariable($key, $val, "Process") }
}
```

### Rotating a Secret

1. Generate new value: `python -c "import secrets; print(secrets.token_urlsafe(48))"`
2. Update User-scope env var:
   ```powershell
   [System.Environment]::SetEnvironmentVariable("SECRET_NAME", "new-value", "User")
   ```
3. Update `infra/docker/env/staging.env` (or production secrets store)
4. Restart affected containers: `docker compose restart api`
5. Verify service healthy: `Invoke-WebRequest http://localhost:8000/health/live`

### Never store secrets in:
- Source code or config files checked into Git
- Docker image layers
- Log output (ensured by `SENSITIVE_DATA_NEVER_LOGGED`)

---

## 12. Log Retention Policy

**Retention periods:**
- Application logs (Docker stdout/stderr): **30 days** (configure via Docker log driver `max-file=30`)
- Prometheus metrics: **15 days** (default `--storage.tsdb.retention.time=15d`)
- Grafana dashboard data: follows Prometheus retention
- Audit logs: **90 days** (audit log entries in application logs, retained per log policy)
- Database backups: **30 days** (daily snapshots, oldest purged at 30d)

**Docker log rotation** (add to daemon.json):
```json
{
  "log-driver": "json-file",
  "log-opts": {
    "max-size": "100m",
    "max-file": "30"
  }
}
```

---

## 13. Deployment Architecture

AnubisShieldVPN runs on Docker Compose with three compose files:

| File | Purpose |
|------|---------|
| `infra/docker/docker-compose.yml` | Base stack: PostgreSQL, Redis, API (FastAPI), Control Plane |
| `infra/docker/docker-compose.staging.yml` | Staging overrides: env var injection, staging-specific ports |
| `infra/docker/docker-compose.monitoring.yml` | Observability: Prometheus, Grafana, Alertmanager, postgres-exporter |

**Startup sequence** (correct order to avoid dependency failures):
```powershell
$env:ANUBIS_POSTGRES_PASSWORD = [System.Environment]::GetEnvironmentVariable("ANUBIS_POSTGRES_PASSWORD", "User")
Set-Location infra/docker
docker compose -f docker-compose.yml -f docker-compose.staging.yml up -d
docker compose -f docker-compose.monitoring.yml up -d
```

**Container responsibilities:**
- `anubis-postgres` — PostgreSQL 15, port 5432; persistent volume `pg_data`
- `anubis-redis` — Redis 7, port 6379; in-memory only (ephemeral)
- `anubis-api` — FastAPI app, port 8000; stateless, horizontally scalable
- `anubis-control-plane` — Node assignment and health aggregation, port 8001
- `anubis-prometheus` — Metrics collection, port 9090; 15d TSDB retention
- `anubis-grafana` — Dashboards, port 3000; persistent volume `grafana_data`
- `anubis-alertmanager` — Alert routing, port 9093

---

## 14. Response SLA

| Severity | Definition | Acknowledgement | Resolution Target |
|----------|-----------|----------------|------------------|
| P1 — Critical | API down, all users impacted | 15 minutes | 1 hour |
| P2 — High | Partial outage, >20% error rate | 30 minutes | 4 hours |
| P3 — Medium | Degraded performance, SLO at risk | 1 hour | 8 hours |
| P4 — Low | Minor issue, no user impact | Next business day | 5 days |

**Escalation path:**
1. Alert fires → Alertmanager → monitoring-alerts@anubisshield.dev
2. No ack within SLA → engineering-on-call@anubisshield.dev
3. P1 unresolved >30 min → leadership@anubisshield.dev

---

## 15. Escalation Procedures

### Who to Contact

| Issue Type | First Responder | Escalation |
|-----------|----------------|-----------|
| API/service outage | On-call engineer | Engineering lead |
| Database corruption | Database admin / Engineering lead | Leadership |
| Security breach | Security lead | Leadership + Legal |
| VPN node failure | Network/Infra engineer | Engineering lead |
| Billing issues | Billing support | Product lead |

### Escalation Steps
1. Assess severity using SLA table above
2. Open incident via `POST /v1/admin/incidents` or manual Slack alert
3. Create incident in internal tracker with: severity, scope, timeline, owner
4. Update status page every 30 minutes during active incidents
5. Post-incident review required for all P1 and P2 incidents

---

## 16. Break-Glass Procedures

### Emergency DB Access
```powershell
# Direct psql access when API is down
$env:ANUBIS_POSTGRES_PASSWORD = [System.Environment]::GetEnvironmentVariable("ANUBIS_POSTGRES_PASSWORD", "User")
docker exec -it anubis-postgres psql -U anubis -d anubis
```

### Force Rollback Without Scripts
```powershell
# Emergency rollback to stable image
$stableTag = Get-Content infra/docker/.rollout-stable-tag
Set-Location infra/docker
$env:API_IMAGE_TAG = $stableTag
docker compose -f docker-compose.yml -f docker-compose.staging.yml up -d --no-deps api
```

### Disable All User Access
```powershell
# Stop API (traffic returns 502 from upstream proxy)
docker compose -f infra/docker/docker-compose.yml stop api
```

### Revoke All JWT Sessions
```sql
-- Invalidate all refresh tokens (forces re-login for all users)
UPDATE refresh_tokens SET revoked = true WHERE revoked = false;
```

---

## 17. Post-Rollback Verification

After executing `scripts/rollout-rollback.ps1`, verify the following:

1. **Image tag confirmed:**
   ```powershell
   docker inspect anubis-api --format "{{.Config.Image}}"
   ```
2. **Health checks passing:**
   ```powershell
   Invoke-WebRequest http://localhost:8000/health/live
   Invoke-WebRequest http://localhost:8000/health/ready
   ```
3. **Error rate normalized:** Check Grafana TIER 1 error rate panel — should return to < 1% within 2 minutes
4. **Active sessions preserved:** `GET /v1/sessions` should return sessions (no data loss)
5. **Audit log entry:** Confirm rollback event logged in API audit logs:
   ```powershell
   docker logs anubis-api --tail 50 | Select-String "rollback"
   ```
6. **Prometheus scraping:** `curl http://localhost:9090/api/v1/targets` — API target should be UP
7. **If rollback insufficient:** Escalate to engineering lead immediately; consider maintenance window

---

## 18. Status Page Update Procedure

When a service degradation or outage occurs:

1. **Verify the incident** — confirm via Grafana dashboard (TIER 1 error rate, TIER 2 service health)
2. **Create incident in API** (or let rollback script create one automatically):
   ```powershell
   $token = $env:ANUBIS_ADMIN_TOKEN
   $uri = "http://localhost:8000/v1/admin/incidents?title=Service+Degradation&description=API+elevated+error+rate&severity=warning&affected_service=api"
   Invoke-RestMethod -Method POST -Uri $uri -Headers @{Authorization="Bearer $token"}
   ```
3. **Check public status** — `GET /v1/status` updates automatically from open incidents
4. **Update incident severity** if escalation required:
   ```powershell
   # Update to critical once confirmed outage
   $incidentId = "<id from step 2>"
   $uri2 = "http://localhost:8000/v1/admin/incidents/$incidentId"
   Invoke-RestMethod -Method PATCH -Uri $uri2 -Headers @{Authorization="Bearer $token"} -Body '{"severity":"critical"}' -ContentType application/json
   ```
5. **Resolve incident** once service recovered:
   ```powershell
   Invoke-RestMethod -Method PATCH -Uri "$uri2" -Headers @{Authorization="Bearer $token"} -Body '{"status":"resolved"}' -ContentType application/json
   ```
6. **Verify status page clear**: `Invoke-WebRequest http://localhost:8000/v1/status` — should show `operational`

---

## 19. User Notification Templates

### In-App Maintenance Notification
```
Subject: Scheduled Maintenance – [DATE] [TIME] UTC

AnubisShield will undergo scheduled maintenance on [DATE] from [START TIME] to [END TIME] UTC.
During this time, VPN connections may be temporarily interrupted.

What to expect:
- Existing connections may be dropped
- New connections may fail temporarily
- Your account and subscription data are safe

We will notify you when maintenance is complete. Thank you for your patience.
```

### Service Degradation Alert
```
Subject: AnubisShield Service Alert

We are currently investigating elevated error rates on the AnubisShield VPN service.
Some users may experience connection failures or slow performance.

Status: Investigating
Affected: VPN connections in [REGION]
Started: [TIMESTAMP]

We will provide an update within 30 minutes.

Monitor status at: https://anubisshield.dev/status
```

### Incident Resolution
```
Subject: AnubisShield Service Restored

The service degradation affecting AnubisShield VPN has been resolved.

Incident: [DESCRIPTION]
Duration: [START] to [END] UTC ([DURATION])
Root cause: [BRIEF DESCRIPTION]

All systems are now operating normally. Please reconnect your VPN if needed.

We apologize for any inconvenience caused.
```

### Beta Welcome Email
```
Subject: Welcome to AnubisShield Beta!

Your beta invite has been redeemed. Welcome to AnubisShield Wave [N] Beta Testing!

Your invite code: [CODE]
Wave: [N]
Access expires: [DATE]

Getting started:
1. Download the AnubisShield app
2. Sign in with the email you registered
3. Connect to VPN — your first session is auto-configured

Please share your feedback via the app's feedback feature. All reports are reviewed within 48 hours.

Thank you for helping us build a better product.
```

---

## 20. Contact List

**Purpose:** Centralised reference for all on-call, escalation, and support contacts.

> **Note:** Replace placeholder values with real credentials before launch. Store actual tokens/passwords in your secrets manager — **never** commit them to the repo.

### Engineering On-Call

| Role | Name | Primary Contact | Secondary Contact |
|------|------|----------------|-------------------|
| Backend On-Call | [ENGINEER NAME] | Slack: @backend-oncall | Phone: +1-XXX-XXX-XXXX |
| Mobile On-Call | [ENGINEER NAME] | Slack: @mobile-oncall | Phone: +1-XXX-XXX-XXXX |
| Infrastructure | [ENGINEER NAME] | Slack: @infra-oncall | Phone: +1-XXX-XXX-XXXX |
| Security Lead | [ENGINEER NAME] | Slack: @security | Email: security@anubisshield.vpn |

### Slack Channels

| Channel | Purpose |
|---------|---------|
| `#ops-alerts` | Automated alert delivery (Alertmanager webhook) |
| `#incidents` | Active incident coordination |
| `#deployments` | Deployment announcements and rollback decisions |
| `#beta-feedback` | Wave 1 beta tester feedback triage |
| `#engineering` | General engineering discussion |

### PagerDuty

| Service | Escalation Policy | URL |
|---------|------------------|-----|
| AnubisShield API | api-oncall-policy | https://anubisshield.pagerduty.com/services/[SERVICE_ID] |
| Infrastructure | infra-oncall-policy | https://anubisshield.pagerduty.com/services/[SERVICE_ID] |

**PagerDuty API key (read-only):** Stored in secrets manager as `pagerduty/api-key-readonly`

### Email Groups

| Group | Address | Members |
|-------|---------|---------|
| Engineering | engineering@anubisshield.vpn | All engineers |
| Security | security@anubisshield.vpn | Security lead + CTO |
| Legal | legal@anubisshield.vpn | Legal counsel |
| Privacy | privacy@anubisshield.vpn | Data protection officer |
| Support | support@anubisshield.vpn | Support team + rotating on-call |

### External Vendors

| Vendor | Purpose | Support URL | SLA |
|--------|---------|-------------|-----|
| Stripe | Payment processing | https://support.stripe.com | 24/7 critical |
| Cloudflare / CDN | DDoS protection, DNS | https://support.cloudflare.com | 24/7 enterprise |
| Cloud Provider | Compute, storage | [CLOUD_SUPPORT_URL] | Enterprise |
| [VPN Node Provider] | WireGuard server nodes | [VENDOR_SUPPORT_URL] | [SLA] |

### Emergency Contacts

| Scenario | Contact |
|----------|---------|
| Data breach | security@anubisshield.vpn + Legal + CTO immediately |
| Payment system outage | Stripe status: https://status.stripe.com |
| Complete infrastructure failure | Cloud provider support + infra@anubisshield.vpn |
| GDPR data subject request | privacy@anubisshield.vpn (respond within 30 days) |

### Incident Communications

Use these channels when an incident is declared:

| Channel | Purpose | Owner |
|---------|---------|-------|
| `#ops-alerts` | Automated paging and alert fan-out | Infrastructure |
| `#incidents` | Live incident coordination and updates | Incident commander |
| `#deployments` | Rollback / deploy notices | Release manager |
| `#engineering` | Engineering awareness | Engineering lead |
| `#beta-feedback` | Tester-facing product feedback | Product |

#### First 15 Minutes

1. Acknowledge the alert in `#incidents`.
2. Assign an incident commander and a communications owner.
3. Post a status update in `#deployments` if a deploy or rollback is involved.
4. Notify support and on-call engineers through the email groups above.
5. Update the status page if customer impact is user-visible.

#### Support Briefing Checklist

- [ ] Support team has the launch summary and known issues list
- [ ] Support team knows escalation path for billing, auth, and VPN connectivity problems
- [ ] Support team has canned replies for sign-up, subscription, and outage questions
- [ ] Support team knows where to send evidence for bug reports

#### On-Call Distribution Checklist

- [ ] Runbook link shared in `#ops-alerts`
- [ ] Runbook link shared in `#engineering`
- [ ] Runbook link included in the on-call handover email
- [ ] Runbook link added to the team wiki / handbook
- [ ] On-call engineer confirms receipt

### App Store Readiness Checklist

Use this section to prepare the App Store / TestFlight submission package.

| Item | Owner | Status | Notes |
|------|-------|--------|-------|
| App privacy policy linked in listing | Product / Legal | Pending | Link to [PRIVACY_POLICY.md](PRIVACY_POLICY.md) and App Store privacy details |
| Permissions explained to users | Mobile | Pending | Document location / purpose for location, VPN, notifications, and storage permissions |
| Beta testing agreement prepared | Legal / Product | Pending | TestFlight beta terms and tester acknowledgement |
| Build number and version in sync | Mobile / API | Verified | Mobile 0.1.0+1, API 0.1.0 |

#### Submission Notes

- Include a concise privacy summary in the App Store metadata.
- Ensure screenshots reflect the current beta UI and onboarding flow.
- Verify TestFlight external testing group access before submission.
- Confirm the beta support email alias is monitored.

### Leadership Sign-Off

Record final pre-launch approvals here before GO / NO-GO.

| Lead | Role | Decision | Timestamp | Notes |
|------|------|----------|-----------|-------|
| [NAME] | Engineering Lead | Pending | [TBD] | Review test coverage, rollout status, and blockers |
| [NAME] | Operations Lead | Pending | [TBD] | Verify infrastructure, runbooks, and on-call readiness |
| [NAME] | Product Lead | Pending | [TBD] | Confirm beta scope, cohort, and customer comms |
| [NAME] | Security Lead | Pending | [TBD] | Confirm secrets, logs, access controls, and threat model |

#### GO / NO-GO Criteria

- GO only when all critical launch items are complete or have an approved mitigation.
- NO-GO if any item in DNS, TLS, WireGuard, alerting, sign-off, or App Store submission remains blocked.

---

## Runbook Updates

Last Updated: 2025-05-17
Next Review: 2025-07-01

---

## Runbook Review Record

This runbook must be reviewed and approved by the ops team before each major rollout.

| Date | Reviewer | Role | Status | Notes |
|------|----------|------|--------|-------|
| 2025-05-17 | [OPS LEAD NAME] | Engineering / Ops Lead | Pending | Pre-launch review |

**Distribution checklist:**
- [ ] Shared in #ops-alerts Slack channel
- [ ] Added to engineering wiki / Google Drive
- [ ] Included in on-call handover email to all on-call engineers
- [ ] Linked in team onboarding docs

**Last distributed:** 2025-05-17 (pending Slack/wiki setup)

When adding new features/services, update this runbook:
1. Add detection criteria
2. Add investigation steps
3. Add resolution procedures
4. Add escalation criteria
