# VPN + Website Execution Plan

Date: 2026-05-16

This plan runs two tracks in parallel:

- Track A: VPN release readiness (risk reduction first)
- Track B: Landing website preparation (ready before app-store publishing)

## Track A: VPN Release Readiness (Priority)

### A1. Authentication Hardening (Week 1)

- Implement refresh token endpoint and rotation policy.
- Implement logout and token revocation.
- Verify protected endpoint coverage for user/admin scopes.
- Add tests for token expiry, refresh, revocation, and replay prevention.

Exit criteria:

- Auth test suite passes.
- No endpoint that should be protected is accessible without a valid token.

### A2. Support Backend Integration (Week 1-2)

- Create support ticket endpoint in API.
- Add support ticket persistence model and admin review endpoint.
- Connect mobile Contact Support screen to submit structured support requests.
- Add request_id and device/session metadata capture.

Exit criteria:

- User can submit support request from app.
- Admin can list/search support requests.

### A3. Reliability and Observability Gate (Week 2)

- Validate Prometheus metrics scrape for API and control-plane.
- Validate alert rules with synthetic failures.
- Verify rollout scripts and rollback behavior in dry run and staging.

Exit criteria:

- Alert test fire and notification received.
- Rollback tested and documented.

### A4. Data Protection and Recoverability (Week 2)

- Confirm migration path for production DB.
- Test backup and restore procedure end-to-end.
- Add checklist evidence in docs.

Exit criteria:

- Recovery procedure completed in test window.
- Data integrity checks pass after restore.

### A5. Release Validation (Week 3)

- Execute end-to-end scenarios:
  - signup -> verify -> connect -> reconnect -> disconnect
  - support ticket submit -> admin triage
- Confirm crash-free and battery baseline acceptance.

Exit criteria:

- Release candidate approved for store publishing.

## Track B: Landing Website Preparation (Parallel)

### B1. Website Skeleton (Done)

- Static one-page site created in `apps/landing`.
- Includes hero, features, FAQ, download CTAs, support/legal placeholders.

### B2. Content Finalization

- Final value proposition and trust messaging.
- Final legal links and support email.
- Add store badges and store URLs.

### B3. Analytics and Attribution

- Add click events for Android/iOS download buttons.
- Add campaign UTM strategy for acquisition channels.

### B4. Hostinger Publish

- Upload static files to `public_html`.
- Verify HTTPS and domain resolution.
- Set simple update procedure for content changes.

## Integration Milestones

### Milestone 1 (End of Week 1)

- Auth hardening complete.
- Support API design complete.
- Landing skeleton reviewed and approved.

### Milestone 2 (End of Week 2)

- Support flow connected end-to-end.
- Observability and rollback gates validated.
- Landing content and links finalized.

### Milestone 3 (Launch Candidate)

- Mobile app ready for store release.
- Website live on Hostinger with real download links.

## Immediate Next Build Tasks

1. Implement auth refresh + revocation endpoints and tests.
2. Add support_ticket model + API routes.
3. Wire Contact Support screen to send support requests.
4. Replace landing placeholders with final brand/legal content.
