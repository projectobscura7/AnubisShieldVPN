"""End-to-end integration tests for the full user journey.

Covers L223: End-to-end user signup -> subscription -> VPN connection tested.

Flow:
  1. User signs up (creates account)
  2. User subscribes to a plan
  3. User registers a device
  4. User initiates a VPN session (control plane mocked)
"""

import pytest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from app.db_models import SubscriptionPlan, User
from app.routers.auth import sign_up
from app.routers.billing import start_subscription
from app.routers.devices import register_device
from app.routers.sessions import create_session
from app.schemas import (
    AuthSignUpRequest,
    DeviceRegistrationRequest,
    SessionCreateRequest,
)

pytestmark = pytest.mark.asyncio


# ── helpers ────────────────────────────────────────────────────────────────────

def _req() -> SimpleNamespace:
    return SimpleNamespace(
        state=SimpleNamespace(request_id="e2e-test-rid"),
        headers={},
        client=SimpleNamespace(host="127.0.0.1"),
    )


async def _seed_plan(db, code: str = "pro") -> SubscriptionPlan:
    plan = SubscriptionPlan(
        code=code,
        display_name="Pro",
        monthly_price_cents=999,
        max_devices=5,
    )
    db.add(plan)
    await db.commit()
    await db.refresh(plan)
    return plan


def _mock_control_plane_response() -> MagicMock:
    """Mock httpx response for the control plane assignment endpoint."""
    mock_response = MagicMock()
    mock_response.raise_for_status = MagicMock()
    mock_response.json = MagicMock(return_value={
        "region": "de",
        "endpoint": "vpn.de.example.com:51820",
        "server_public_key": "ABC123serverkey==",
    })
    return mock_response


# ── Full E2E Flow ──────────────────────────────────────────────────────────────

class TestE2EUserJourney:
    async def test_signup_subscribe_device_session(self, db_session):
        """
        Full journey: sign up -> subscribe -> register device -> start VPN session.

        Validates that all four steps succeed and return consistent user/device IDs.
        """
        # ── Step 1: Sign up ──────────────────────────────────────────────────
        signup_payload = AuthSignUpRequest(
            email="alice@vpn-e2e.test",
            password="Secure123!",
        )
        auth_response = await sign_up(signup_payload, _req(), db_session)

        assert auth_response.access_token
        assert auth_response.user_id
        user_id = auth_response.user_id
        user_email = auth_response.email
        assert user_email == "alice@vpn-e2e.test"

        # ── Step 2: Subscribe to a plan ──────────────────────────────────────
        await _seed_plan(db_session, "pro")
        user_claims = {"sub": user_id, "role": "user"}

        subscription = await start_subscription("pro", _req(), user_claims, db_session)

        assert subscription.plan_code == "pro"
        assert subscription.status == "active"
        assert subscription.max_devices == 5

        # ── Step 3: Register a device ────────────────────────────────────────
        device_payload = DeviceRegistrationRequest(
            device_id="e2e-device-001",
            public_key="AAAA" + "B" * 40 + "==",
            platform="android",
        )
        device_response = await register_device(device_payload, _req(), user_claims, db_session)

        assert device_response.device_id == "e2e-device-001"
        assert device_response.status in ("registered", "updated")

        # ── Step 4: Create VPN session (control plane mocked) ────────────────
        session_payload = SessionCreateRequest(
            device_id="e2e-device-001",
            preferred_region="de",
        )

        mock_client = AsyncMock()
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)
        mock_client.post = AsyncMock(return_value=_mock_control_plane_response())

        with patch("app.routers.sessions.httpx.AsyncClient", return_value=mock_client):
            session_response = await create_session(
                session_payload, _req(), user_claims, db_session
            )

        assert session_response.session_id
        assert session_response.assigned_region == "de"
        assert session_response.endpoint == "vpn.de.example.com:51820"
        assert session_response.server_public_key == "ABC123serverkey=="
        assert session_response.client_private_key  # WireGuard key generated
        assert session_response.client_address  # IP assigned
        assert session_response.dns  # DNS servers provided

    async def test_signup_duplicate_email_rejected(self, db_session):
        """Signing up with an already-registered email returns 409."""
        from fastapi import HTTPException

        payload = AuthSignUpRequest(email="bob@vpn-e2e.test", password="Pass456!")
        await sign_up(payload, _req(), db_session)

        with pytest.raises(HTTPException) as exc:
            await sign_up(payload, _req(), db_session)
        assert exc.value.status_code == 409

    async def test_session_without_device_raises_404(self, db_session):
        """Creating a session for an unregistered device returns 404."""
        from fastapi import HTTPException

        signup_payload = AuthSignUpRequest(
            email="carol@vpn-e2e.test",
            password="Pass789!",
        )
        auth_response = await sign_up(signup_payload, _req(), db_session)
        user_claims = {"sub": auth_response.user_id, "role": "user"}

        session_payload = SessionCreateRequest(device_id="ghost-device-xyz")

        with pytest.raises(HTTPException) as exc:
            await create_session(session_payload, _req(), user_claims, db_session)
        assert exc.value.status_code == 404

    async def test_control_plane_down_returns_503(self, db_session):
        """When the control plane is unavailable, session creation returns 503."""
        import httpx
        from fastapi import HTTPException

        # Create user and register device
        signup_payload = AuthSignUpRequest(email="dave@vpn-e2e.test", password="Pass000!")
        auth_response = await sign_up(signup_payload, _req(), db_session)
        user_claims = {"sub": auth_response.user_id, "role": "user"}

        device_payload = DeviceRegistrationRequest(
            device_id="dave-device-001",
            public_key="DDDD" + "E" * 40 + "==",
            platform="ios",
        )
        await register_device(device_payload, _req(), user_claims, db_session)

        # Mock a control plane failure
        mock_client = AsyncMock()
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)
        mock_client.post = AsyncMock(
            side_effect=httpx.ConnectError("Connection refused")
        )

        session_payload = SessionCreateRequest(device_id="dave-device-001")

        with patch("app.routers.sessions.httpx.AsyncClient", return_value=mock_client):
            with pytest.raises(HTTPException) as exc:
                await create_session(session_payload, _req(), user_claims, db_session)

        assert exc.value.status_code == 503
