1. User signs in on mobile app.
2. Device is registered and keypair is generated locally.
3. App requests tunnel session from API.
4. API generates tunnel config with assigned node and returns to mobile.
5. Mobile app calls platform-specific VPN API to establish tunnel.
6. User can now route traffic through VPN.

## Failover and Session Rebind Flow

### Problem
- Mobile devices may lose connection to assigned node due to network changes, node failures, or regional unavailability.
- Static node assignments don't adapt to changing conditions.

### Solution: Explicit Session Rebind

The system implements automatic failover using explicit mobile-initiated session rebind:

1. **Connection Monitoring**: Mobile app detects tunnel connection failure or degradation.
2. **Rebind Request**: App calls `POST /v1/sessions/{session_id}/rebind` to request new node assignment.
3. **New Assignment**: API validates session ownership and assigns new optimal node via Control Plane.
4. **Tunnel Update**: Mobile app receives new tunnel config and updates WireGuard connection.
5. **Continuous Service**: Traffic resumes through new node without user intervention.

### Key Benefits
- Mobile-driven: Device has best visibility into connection quality
- User-safe: No implicit reconnections that could leak traffic
- Auditable: Each rebind is logged with request_id and timestamps
- Load-aware: New node chosen using health metrics (latency, packet loss, load)

### API Contract

**Request**: `POST /v1/sessions/{session_id}/rebind`
```json
{
	"session_id": "sess-123",
	"preferred_region": "us"  // optional, defaults to current region
}
```

**Response**: `200 OK`
```json
{
	"session_id": "sess-123",
	"assigned_region": "us",
	"endpoint": "203.0.113.1:51820",
	"server_public_key": "...",
	"client_address": "10.12.0.5/32",
	"client_private_key": "...",
	"dns": ["1.1.1.1", "8.8.8.8"],
	"rebind_reason": "node_unhealthy"
}
```

**Error Responses**:
- `404 Not Found`: Session doesn't exist
- `403 Forbidden`: User doesn't own the session
- `503 Service Unavailable`: Control plane unreachable

### Implementation Details

**Backend (FastAPI API)**:
- `rebind_session()` endpoint validates session ownership via JWT claims
- Updates session with new node assignment from Control Plane
- Returns complete new tunnel config for immediate use

**Control Plane Assignment**:
- Applies same scoring algorithm as initial assignment
- Considers node health (latency, packet loss, load) from recent samples
- Prefers healthy nodes in requested region

**Mobile App**:
- `rebindSession()` method in VpnController
- Called when tunnel connection is detected as unhealthy
- Replaces current session config and reconnects WireGuard
- Handles all error cases with user-friendly messages
# Architecture Overview

## Goals

- Reliable VPN access on unstable mobile networks.
- Strong privacy defaults and transport security.
- Fast connect and resilient reconnect behavior.

## Components

### 1) Mobile App (Flutter)

Responsibilities:
- Authentication and device registration
- Request tunnel profile from API
- Start/stop tunnel via platform-specific VPN APIs
- Collect minimal privacy-safe connection telemetry

### 2) Public API (FastAPI)

Responsibilities:
- User auth and device lifecycle
- Session issuance
- Policy enforcement (plan, region, limits)
- Return tunnel assignment metadata

### 3) Control Plane

Responsibilities:
- Manage VPN nodes and health
- Assign optimal nodes by policy and score
- Rotate keys and revoke compromised sessions
- Provide failover targets

### 4) Data Stores

- PostgreSQL: users, devices, plans, sessions, policy state
- Redis: hot cache for node health and rate limiting

### 5) VPN Edge Nodes

- WireGuard-enabled hosts in multiple regions
- Short-lived assignment records
- Observability endpoint for health and capacity

## Core Connect Flow

1. User signs in on mobile app.
2. Device is registered and keypair is generated locally.
3. App requests tunnel session from API.
4. API asks control plane for best node assignment.
5. App receives WireGuard profile and endpoint.
6. Tunnel starts; periodic health signals drive adaptive failover.

## Security Baselines

- Device private keys never leave device.
- API tokens short-lived; refresh with rotation.
- Strict transport security and certificate pinning.
- Minimal data collection; no browsing payload inspection.

## Reliability Baselines

- Exponential backoff with jitter for retries.
- Graceful degradation when network is constrained.
- Session continuity with precomputed failover nodes.
