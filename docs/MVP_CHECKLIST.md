# MVP Checklist

## Phase Status

- [x] Phase 4 security baseline signed off (see docs/SECURITY_THREAT_MODEL_CHECKLIST.md)

## Product

- [ ] Brand: AnubisShield VPN
- [ ] Value proposition finalized
- [ ] Pricing model draft

## Mobile

- [ ] Flutter project scaffolding
- [ ] Auth screens
- [ ] Home screen with connect toggle
- [ ] Server selection UI
- [ ] Connection state management
- [ ] Android tunnel integration

## Backend

- [ ] FastAPI scaffold
- [ ] Auth endpoints
- [ ] Device registration endpoints
- [ ] Session issuance endpoint
- [ ] Node selection endpoint

## Control Plane

- [ ] Node registry model
- [ ] Health check ingestion
- [ ] Assignment algorithm
- [ ] Key rotation job

## Security

- [x] Secrets management wired
- [x] Certificate pinning in client
- [x] Key storage hardened
- [x] Basic audit logging

## DevOps

- [x] Docker Compose for local stack
- [x] CI pipeline for lint/test/build
- [x] Staging environment baseline
- [x] Monitoring and alerting baseline

## QA

- [x] Device matrix defined
- [x] Connectivity stress tests
- [x] Battery impact baseline
- [x] Crash-free target baseline
