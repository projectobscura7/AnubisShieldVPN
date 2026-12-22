# AnubisShield VPN

## Mission

Our mission is to redefine digital privacy by creating a VPN that transforms every PC into a secure, anonymous, and encrypted environment. We believe that true freedom online requires more than just hiding an IP address — it demands complete protection of identity, data, and device integrity. Our solution ensures that when activated, all traffic is encrypted end-to-end, IP addresses are masked, and MAC identifiers are randomized, eliminating every possible leak or trace. We are committed to building a system that empowers users with absolute confidence: no surveillance, no exposure, no compromise. With one click, the internet becomes a safe, unrestricted space where security, privacy, and anonymity are guaranteed.

- **Vision** — Not just a VPN, but a redefinition of digital privacy.
- **Scope** — Goes beyond IP masking to include MAC protection and full encryption.
- **Promise** — Absolute confidence, no leaks, no compromises.
- **User Experience** — One-click simplicity with maximum security.

## Chosen v1 Technical Direction

- Mobile client: Flutter (Android-first, iOS second)
- Desktop client: Windows/macOS (roadmap — post-mobile launch)
- VPN protocol: WireGuard
- Backend API: FastAPI (Python)
- Data store: PostgreSQL + Redis
- Control plane: Python service for node health, key rotation, and assignment
- Infra: Docker for local dev, Terraform for cloud deployment

## Monorepo Structure

- `apps/mobile` - Flutter app (UI, onboarding, tunnel control, telemetry)
- `backend/api` - Public API (auth, plans, devices, session management)
- `backend/control-plane` - VPN node orchestration and allocation logic
- `infra/docker` - Local stack containers
- `infra/terraform` - Cloud infrastructure definitions
- `docs` - Product, security, architecture, and release docs
- `scripts` - Developer automation scripts

## 0-100 Delivery Plan (Summary)

1. Foundation: repo, coding standards, CI, threat model
2. Core architecture: API schema, auth, node model, telemetry model
3. VPN control path: WireGuard key lifecycle and endpoint assignment
4. Mobile MVP: onboarding, one-tap connect, server selection, kill switch UX
5. Security hardening: key rotation, secure storage, tamper-resistant defaults
6. Reliability: retries, poor-network handling, offline-safe states
7. Growth features: subscriptions, referral, localized onboarding
8. QA and release: device matrix, performance benchmarks, staged rollout
9. Desktop expansion: Windows/macOS client with full feature parity, MAC randomization, and one-click activation

Detailed steps are in `docs/ROADMAP.md`.

## Start Here

1. Read `docs/ARCHITECTURE.md`
2. Execute `docs/ROADMAP.md` phase-by-phase
3. Implement MVP checklist from `docs/MVP_CHECKLIST.md`

## Immediate Next Build Step

The initial codebases are already scaffolded:

- Flutter app code in `apps/mobile/lib`
- FastAPI services in `backend/api` and `backend/control-plane`
- Docker Compose stack in `infra/docker`

Focus now on environment setup and first end-to-end local run.
