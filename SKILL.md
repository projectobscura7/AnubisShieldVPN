# SKILL: AnubisShield VPN Development

## Goal
Move the product from scaffolded MVP to a runnable Android-first VPN flow with stable backend APIs and control-plane assignment.

## Current State Snapshot
- Mobile app has onboarding, home screen, and diagnostics card.
- Mobile client calls:
  - POST /v1/devices/register
  - POST /v1/sessions
- API and control-plane services are scaffolded, route-wired, and request-id instrumented.
- Device identity persistence is implemented in mobile app startup.
- Mobile API layer has retries, timeouts, and structured error metadata.
- API and control-plane route tests are implemented.
- CI runs backend API and control-plane tests on push and pull requests.
- Runtime verification is blocked on missing local Docker and Flutter executables.

## Primary Workflow
1. Validate backend contracts first.
2. Wire mobile state transitions and errors.
3. Verify local stack health endpoints.
4. Run end-to-end connect simulation.
5. Harden retries, diagnostics, and persistence.

## Repo Areas
- apps/mobile: Flutter UI, state, API client, platform channel bridge.
- backend/api: Public FastAPI service.
- backend/control-plane: Node assignment and orchestration logic.
- infra/docker: Local container stack.
- docs: Architecture and roadmap references.

## Commands To Use When Environment Is Ready
- docker compose up --build -d (from infra/docker)
- Invoke-RestMethod http://localhost:8000/health/live
- Invoke-RestMethod http://localhost:8010/health/live
- flutter pub get (from apps/mobile)
- flutter run (from apps/mobile)

## Definition Of Done For Next Milestone
- Local API and control-plane both healthy.
- Mobile can register device and create session successfully.
- Home screen shows connected state and endpoint details.
- Error states are user-friendly and recoverable.

## Next High-Value Tasks
- Run end-to-end verification once Docker and Flutter are available.
- Add control-plane health ingestion and key rotation MVP routes.
- Add mobile integration tests for connection state transitions.
- Add release workflow for staged builds and artifacts.
