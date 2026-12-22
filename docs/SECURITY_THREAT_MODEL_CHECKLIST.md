# Security Threat Model and Test Checklist

Date: 2026-05-13
Status: Phase 4 Security Baseline Sign-off Complete

## Scope

This document covers the Phase 4 security baseline for:
1. Mobile app transport and credential handling
2. API authentication and abuse controls
3. Operational security controls required before moving to the next phase

## System Boundaries

1. Mobile client: auth, session requests, local secret storage
2. API service: auth, session issuance, policy enforcement, audit logs
3. Control-plane dependency: node assignment and health-based decisions

## Assets

1. User credentials and issued JWTs
2. Device identifiers and WireGuard key material
3. Session assignment records and endpoint metadata
4. Audit logs and request correlation identifiers

## Threat Model

1. Transport MITM on mobile-to-API path
Risk: Credential/token interception and response tampering
Control: Certificate pinning for HTTPS API base URL in mobile client
Verification: Pin mismatch returns certificate validation failure; no fallback accepted

2. Local token theft from insecure storage
Risk: Session hijack from extracted auth token
Control: Token moved to encrypted platform secure storage
Verification: Legacy token migration works once; active token no longer persisted in shared preferences

3. Brute-force sign-in attempts
Risk: Account takeover and credential stuffing
Control: Per-identity lockout window and 429 with Retry-After
Verification: Repeated bad credentials trigger lockout and throttle guidance header

4. Excess API request volume abuse
Risk: Resource exhaustion and degraded service
Control: Route-group rate limiting and 429 responses
Verification: Auth/session/default paths enforce configured per-window limits

5. JWT signing-key compromise or rotation drift
Risk: Token forgery or forced logout during rotation
Control: Startup secret validation in staging/production and key-chain verification (primary plus previous)
Verification: Weak/default keys rejected in secure environments; previous-key tokens validate during rotation window

6. Unauthorized session and device operations
Risk: Session hijack, cross-user device misuse
Control: Ownership checks and authenticated endpoints
Verification: Invalid ownership paths return 403 and audited denials

7. Limited forensic visibility
Risk: Delayed incident response and poor traceability
Control: Structured security audit events and X-Request-ID propagation
Verification: Audit events emitted for auth/device/session/account success and denial paths

## Security Test Checklist

1. Mobile certificate pinning
- [x] HTTPS endpoint with valid pinned certificate succeeds
- [x] HTTPS endpoint with unpinned certificate fails
- [x] HTTP local-dev endpoint bypasses pinning by design

2. Mobile secret handling
- [x] Auth token stored in secure storage
- [x] Shared preferences token path removed from active flow
- [x] Sign-out clears secure token

3. API abuse controls
- [x] Global per-route-class rate limiting returns 429
- [x] 429 responses include Retry-After
- [x] Auth lockout returns 429 with Retry-After

4. JWT and secrets controls
- [x] Staging/production rejects default JWT dev key
- [x] Staging/production rejects weak short JWT keys
- [x] Previous signing key remains valid during rotation window

5. Auditability
- [x] Structured audit events for auth sign-in/sign-up
- [x] Structured audit events for device register and session create/rebind
- [x] Structured audit events for account lookup denials/success

## Evidence

1. Passing backend tests:
- backend/api/tests/test_routes.py
- backend/api/tests/test_security_config.py

2. Passing mobile static checks on touched files:
- apps/mobile/lib/main.dart
- apps/mobile/lib/services/api_client.dart
- apps/mobile/lib/services/certificate_pinning_io.dart
- apps/mobile/lib/services/auth_token_store.dart

## Sign-off Decision

Phase 4 security baseline controls are implemented and validated to the level defined for this milestone.

Decision: Ready to proceed to the next phase.
