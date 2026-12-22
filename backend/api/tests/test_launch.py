"""Tests for beta invite/feedback and public status page routers."""

import pytest
import pytest_asyncio
from datetime import datetime, timezone, timedelta
from types import SimpleNamespace

from sqlalchemy import select

from app.db_models import (
    AdminIncident,
    BetaFeedback,
    BetaFeedbackCategory,
    BetaInvite,
    BetaInviteStatus,
    IncidentSeverity,
    IncidentStatus,
)
from app.routers.beta import (
    CreateInviteRequest,
    RedeemInviteRequest,
    SubmitFeedbackRequest,
    create_invites,
    get_wave_stats,
    list_invites,
    redeem_invite,
    revoke_invite,
    submit_feedback,
)
from app.routers.status import get_incident_history, get_service_status

pytestmark = pytest.mark.asyncio


# ── helpers ───────────────────────────────────────────────────────────────────

def _req() -> SimpleNamespace:
    return SimpleNamespace(state=SimpleNamespace(request_id="test-rid"))


def _admin_claims(sub: str = "admin-1") -> dict:
    return {"sub": sub, "role": "admin"}


def _user_claims(sub: str = "user-1") -> dict:
    return {"sub": sub, "role": "user"}


# ── Beta invite tests ─────────────────────────────────────────────────────────

class TestBetaInviteCreation:
    async def test_create_single_invite(self, db_session):
        body = CreateInviteRequest(wave=1, count=1)
        result = await create_invites(body, _req(), _admin_claims(), db_session)

        assert len(result) == 1
        assert result[0].wave == 1
        assert result[0].status == "pending"
        assert len(result[0].code) == 12

    async def test_create_multiple_invites(self, db_session):
        body = CreateInviteRequest(wave=2, count=5)
        result = await create_invites(body, _req(), _admin_claims(), db_session)

        assert len(result) == 5
        codes = {inv.code for inv in result}
        assert len(codes) == 5  # all unique

    async def test_create_invite_with_email(self, db_session):
        body = CreateInviteRequest(wave=1, email="tester@example.com", count=1)
        result = await create_invites(body, _req(), _admin_claims(), db_session)

        assert result[0].email == "tester@example.com"

    async def test_create_invite_with_expiry(self, db_session):
        expiry = datetime.now(timezone.utc) + timedelta(days=7)
        body = CreateInviteRequest(wave=1, count=1, expires_at=expiry)
        result = await create_invites(body, _req(), _admin_claims(), db_session)

        assert result[0].expires_at is not None


class TestBetaInviteListing:
    async def test_list_all_invites(self, db_session):
        body = CreateInviteRequest(wave=1, count=3)
        await create_invites(body, _req(), _admin_claims(), db_session)

        result = await list_invites(_req(), wave=None, status=None,
                                    claims=_admin_claims(), db=db_session)
        assert len(result) >= 3

    async def test_list_invites_filter_wave(self, db_session):
        await create_invites(CreateInviteRequest(wave=1, count=2), _req(), _admin_claims(), db_session)
        await create_invites(CreateInviteRequest(wave=2, count=3), _req(), _admin_claims(), db_session)

        wave1 = await list_invites(_req(), wave=1, status=None, claims=_admin_claims(), db=db_session)
        wave2 = await list_invites(_req(), wave=2, status=None, claims=_admin_claims(), db=db_session)

        assert all(inv.wave == 1 for inv in wave1)
        assert all(inv.wave == 2 for inv in wave2)

    async def test_list_invites_filter_status(self, db_session):
        await create_invites(CreateInviteRequest(wave=1, count=2), _req(), _admin_claims(), db_session)
        pending = await list_invites(_req(), wave=None, status=BetaInviteStatus.pending,
                                     claims=_admin_claims(), db=db_session)
        assert all(inv.status == "pending" for inv in pending)


class TestBetaInviteRedeem:
    async def test_redeem_valid_invite(self, db_session):
        created = await create_invites(
            CreateInviteRequest(wave=1, count=1), _req(), _admin_claims(), db_session
        )
        code = created[0].code

        result = await redeem_invite(
            RedeemInviteRequest(code=code), _req(), _user_claims(), db_session
        )
        assert result.status == "accepted"
        assert result.accepted_at is not None

    async def test_redeem_invalid_code_raises_404(self, db_session):
        from fastapi import HTTPException
        with pytest.raises(HTTPException) as exc:
            await redeem_invite(
                RedeemInviteRequest(code="INVALID-CODE"), _req(), _user_claims(), db_session
            )
        assert exc.value.status_code == 404

    async def test_redeem_already_used_raises_409(self, db_session):
        from fastapi import HTTPException
        created = await create_invites(
            CreateInviteRequest(wave=1, count=1), _req(), _admin_claims(), db_session
        )
        code = created[0].code

        # Redeem once
        await redeem_invite(RedeemInviteRequest(code=code), _req(), _user_claims("u1"), db_session)

        # Redeem again
        with pytest.raises(HTTPException) as exc:
            await redeem_invite(RedeemInviteRequest(code=code), _req(), _user_claims("u2"), db_session)
        assert exc.value.status_code == 409

    async def test_redeem_expired_invite_raises_410(self, db_session):
        from fastapi import HTTPException
        expiry = datetime.now(timezone.utc) - timedelta(hours=1)  # already expired
        created = await create_invites(
            CreateInviteRequest(wave=1, count=1, expires_at=expiry), _req(), _admin_claims(), db_session
        )
        code = created[0].code

        with pytest.raises(HTTPException) as exc:
            await redeem_invite(RedeemInviteRequest(code=code), _req(), _user_claims(), db_session)
        assert exc.value.status_code == 410


class TestBetaInviteRevoke:
    async def test_revoke_pending_invite(self, db_session):
        created = await create_invites(
            CreateInviteRequest(wave=1, count=1), _req(), _admin_claims(), db_session
        )
        invite_id = created[0].id

        await revoke_invite(invite_id, _req(), _admin_claims(), db_session)

        invite = await db_session.get(BetaInvite, invite_id)
        assert invite.status == BetaInviteStatus.revoked

    async def test_revoke_accepted_invite_raises_409(self, db_session):
        from fastapi import HTTPException
        created = await create_invites(
            CreateInviteRequest(wave=1, count=1), _req(), _admin_claims(), db_session
        )
        code = created[0].code
        invite_id = created[0].id

        await redeem_invite(RedeemInviteRequest(code=code), _req(), _user_claims(), db_session)

        with pytest.raises(HTTPException) as exc:
            await revoke_invite(invite_id, _req(), _admin_claims(), db_session)
        assert exc.value.status_code == 409


# ── Beta feedback tests ───────────────────────────────────────────────────────

class TestBetaFeedback:
    async def test_submit_feedback(self, db_session):
        body = SubmitFeedbackRequest(
            wave=1,
            category=BetaFeedbackCategory.performance,
            rating=4,
            message="Connection time is fast but battery drain is noticeable.",
            app_version="1.0.0-beta.1",
            device_model="Pixel 6",
        )
        result = await submit_feedback(body, _req(), _user_claims(), db_session)

        assert result.id is not None
        assert result.category == "performance"
        assert result.rating == 4

    async def test_submit_crash_feedback(self, db_session):
        body = SubmitFeedbackRequest(
            wave=1,
            category=BetaFeedbackCategory.crash,
            message="App crashed when switching servers with kill switch enabled.",
            session_id="sess-abc123",
        )
        result = await submit_feedback(body, _req(), _user_claims(), db_session)
        assert result.category == "crash"

    async def test_submit_feedback_blank_message_fails(self, db_session):
        from pydantic import ValidationError
        with pytest.raises(ValidationError):
            SubmitFeedbackRequest(
                wave=1,
                category=BetaFeedbackCategory.other,
                message="   ",
            )


# ── Beta stats tests ──────────────────────────────────────────────────────────

class TestBetaStats:
    async def test_wave_stats_empty(self, db_session):
        stats = await get_wave_stats(1, _req(), _admin_claims(), db_session)

        assert stats.wave == 1
        assert stats.total_invites == 0
        assert stats.total_feedback == 0

    async def test_wave_stats_with_data(self, db_session):
        # Create 3 invites, accept 1, submit 2 feedback
        created = await create_invites(
            CreateInviteRequest(wave=3, count=3), _req(), _admin_claims(), db_session
        )

        await redeem_invite(
            RedeemInviteRequest(code=created[0].code), _req(), _user_claims(), db_session
        )

        for _ in range(2):
            await submit_feedback(
                SubmitFeedbackRequest(wave=3, category=BetaFeedbackCategory.ui, message="Looks great"),
                _req(), _user_claims(), db_session,
            )

        stats = await get_wave_stats(3, _req(), _admin_claims(), db_session)

        assert stats.wave == 3
        assert stats.total_invites == 3
        assert stats.accepted_invites == 1
        assert stats.pending_invites == 2
        assert stats.total_feedback == 2
        assert stats.feedback_by_category.get("ui", 0) == 2

    async def test_wave_stats_invalid_wave(self, db_session):
        from fastapi import HTTPException
        with pytest.raises(HTTPException) as exc:
            await get_wave_stats(5, _req(), _admin_claims(), db_session)
        assert exc.value.status_code == 400


# ── Status page tests ─────────────────────────────────────────────────────────

class TestStatusPage:
    async def test_operational_when_no_incidents(self, db_session):
        result = await get_service_status(_req(), db_session)

        assert result.overall_status == "operational"
        assert all(c.status == "operational" for c in result.components)
        assert len(result.active_incidents) == 0

    async def test_degraded_with_warning_incident(self, db_session):
        incident = AdminIncident(
            title="API Latency Elevated",
            description="p95 latency above 200ms",
            severity=IncidentSeverity.warning,
            status=IncidentStatus.investigating,
            affected_service="api",
        )
        db_session.add(incident)
        await db_session.commit()

        result = await get_service_status(_req(), db_session)

        assert result.overall_status == "degraded"
        api_component = next(c for c in result.components if c.name == "API")
        assert api_component.status == "degraded"
        assert len(result.active_incidents) == 1

    async def test_major_outage_with_critical_incident(self, db_session):
        incident = AdminIncident(
            title="API Service Down",
            description="API not responding",
            severity=IncidentSeverity.critical,
            status=IncidentStatus.open,
            affected_service="api",
        )
        db_session.add(incident)
        await db_session.commit()

        result = await get_service_status(_req(), db_session)

        assert result.overall_status == "major_outage"
        api_component = next(c for c in result.components if c.name == "API")
        assert api_component.status == "outage"

    async def test_resolved_incidents_not_in_active(self, db_session):
        incident = AdminIncident(
            title="Resolved Issue",
            description="All clear",
            severity=IncidentSeverity.warning,
            status=IncidentStatus.resolved,
            affected_service="api",
        )
        db_session.add(incident)
        await db_session.commit()

        result = await get_service_status(_req(), db_session)

        # Resolved incident should not appear in active_incidents
        assert all(i.status != "resolved" for i in result.active_incidents)
        assert result.overall_status == "operational"

    async def test_incident_history(self, db_session):
        for title, status in [
            ("Old outage", IncidentStatus.resolved),
            ("Current incident", IncidentStatus.investigating),
        ]:
            db_session.add(AdminIncident(
                title=title,
                description="Test",
                severity=IncidentSeverity.warning,
                status=status,
                affected_service="api",
            ))
        await db_session.commit()

        history = await get_incident_history(_req(), days=30, db=db_session)

        assert len(history) == 2

    async def test_incident_history_capped_at_90_days(self, db_session):
        # Days > 90 should be capped to 90
        history = await get_incident_history(_req(), days=999, db=db_session)
        # Just verify it doesn't error
        assert isinstance(history, list)
