"""
Beta testing management router.

Endpoints for Wave 1-4 beta invite codes and tester feedback collection.
Admin endpoints are gated by require_admin_auth.
Feedback submission is available to any authenticated user.
"""
import logging
import secrets
import string
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select, func as sa_func
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import require_active_auth, require_admin_auth
from app.database import get_db_session
from app.monitoring import record_beta_invite_redeemed
from app.db_models import (
    BetaFeedback,
    BetaFeedbackCategory,
    BetaInvite,
    BetaInviteStatus,
)

router = APIRouter(prefix="/v1/beta", tags=["beta"])
logger = logging.getLogger("anubis.api.beta")

_INVITE_CODE_ALPHABET = string.ascii_uppercase + string.digits
_INVITE_CODE_LENGTH = 12


# ── schemas ───────────────────────────────────────────────────────────────────

class CreateInviteRequest(BaseModel):
    wave: int = Field(1, ge=1, le=4)
    email: str | None = Field(None, max_length=320)
    count: int = Field(1, ge=1, le=100, description="Number of codes to generate")
    expires_at: datetime | None = None


class InviteResponse(BaseModel):
    id: str
    code: str
    wave: int
    email: str | None
    status: str
    expires_at: datetime | None
    accepted_at: datetime | None
    created_at: datetime

    model_config = {"from_attributes": True}


class RedeemInviteRequest(BaseModel):
    code: str = Field(..., min_length=1, max_length=32)


class SubmitFeedbackRequest(BaseModel):
    wave: int = Field(1, ge=1, le=4)
    category: BetaFeedbackCategory
    rating: int | None = Field(None, ge=1, le=5)
    message: str = Field(..., min_length=1, max_length=4000)
    app_version: str | None = Field(None, max_length=32)
    os_version: str | None = Field(None, max_length=32)
    device_model: str | None = Field(None, max_length=64)
    session_id: str | None = Field(None, max_length=36)

    @field_validator("message")
    @classmethod
    def message_not_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("message must not be blank")
        return v.strip()


class FeedbackResponse(BaseModel):
    id: str
    wave: int
    category: str
    rating: int | None
    created_at: datetime

    model_config = {"from_attributes": True}


class BetaStatsResponse(BaseModel):
    wave: int
    total_invites: int
    accepted_invites: int
    pending_invites: int
    total_feedback: int
    feedback_by_category: dict[str, int]


# ── helpers ───────────────────────────────────────────────────────────────────

def _generate_code() -> str:
    return "".join(secrets.choice(_INVITE_CODE_ALPHABET) for _ in range(_INVITE_CODE_LENGTH))


# ── admin: invite management ──────────────────────────────────────────────────

@router.post("/invites", response_model=list[InviteResponse], status_code=201)
async def create_invites(
    body: CreateInviteRequest,
    request: Request,
    claims: dict[str, Any] = Depends(require_admin_auth),
    db: AsyncSession = Depends(get_db_session),
) -> list[InviteResponse]:
    """Create one or more beta invite codes (admin only)."""
    admin_id = claims.get("sub", "unknown")
    invites: list[BetaInvite] = []

    for _ in range(body.count):
        # Collision-safe: retry once if duplicate
        for attempt in range(3):
            code = _generate_code()
            existing = await db.scalar(select(BetaInvite).where(BetaInvite.code == code))
            if existing is None:
                break
        else:
            raise HTTPException(status_code=500, detail="Could not generate unique code")

        invite = BetaInvite(
            code=code,
            wave=body.wave,
            email=body.email,
            created_by=admin_id,
            expires_at=body.expires_at,
        )
        db.add(invite)
        invites.append(invite)

    await db.commit()
    for inv in invites:
        await db.refresh(inv)

    logger.info(
        "beta_invites_created admin=%s wave=%d count=%d",
        admin_id, body.wave, len(invites),
    )
    return [InviteResponse.model_validate(inv) for inv in invites]


@router.get("/invites", response_model=list[InviteResponse])
async def list_invites(
    request: Request,
    wave: int | None = None,
    status: BetaInviteStatus | None = None,
    claims: dict[str, Any] = Depends(require_admin_auth),
    db: AsyncSession = Depends(get_db_session),
) -> list[InviteResponse]:
    """List beta invite codes with optional wave/status filters (admin only)."""
    query = select(BetaInvite).order_by(BetaInvite.created_at.desc())
    if wave is not None:
        query = query.where(BetaInvite.wave == wave)
    if status is not None:
        query = query.where(BetaInvite.status == status)

    result = await db.execute(query)
    invites = result.scalars().all()
    return [InviteResponse.model_validate(inv) for inv in invites]


@router.delete("/invites/{invite_id}", status_code=204)
async def revoke_invite(
    invite_id: str,
    request: Request,
    claims: dict[str, Any] = Depends(require_admin_auth),
    db: AsyncSession = Depends(get_db_session),
) -> None:
    """Revoke a pending invite code (admin only)."""
    invite = await db.get(BetaInvite, invite_id)
    if invite is None:
        raise HTTPException(status_code=404, detail="Invite not found")
    if invite.status != BetaInviteStatus.pending:
        raise HTTPException(status_code=409, detail=f"Invite is already {invite.status.value}")

    invite.status = BetaInviteStatus.revoked
    await db.commit()
    logger.info("beta_invite_revoked invite_id=%s by admin=%s", invite_id, claims.get("sub"))


# ── authenticated user: redeem invite ─────────────────────────────────────────

@router.post("/invites/redeem", response_model=InviteResponse)
async def redeem_invite(
    body: RedeemInviteRequest,
    request: Request,
    claims: dict[str, Any] = Depends(require_active_auth),
    db: AsyncSession = Depends(get_db_session),
) -> InviteResponse:
    """Redeem a beta invite code for the authenticated user."""
    user_id = claims.get("sub")

    # Look up by code
    result = await db.execute(
        select(BetaInvite).where(BetaInvite.code == body.code.upper())
    )
    invite = result.scalar_one_or_none()

    if invite is None:
        raise HTTPException(status_code=404, detail="Invalid invite code")

    if invite.status != BetaInviteStatus.pending:
        raise HTTPException(status_code=409, detail=f"Invite code is {invite.status.value}")

    now = datetime.now(timezone.utc)
    if invite.expires_at is not None:
        # SQLite returns naive datetimes; normalise before comparing
        expires = invite.expires_at
        if expires.tzinfo is None:
            expires = expires.replace(tzinfo=timezone.utc)
        if expires < now:
            invite.status = BetaInviteStatus.expired
            await db.commit()
            raise HTTPException(status_code=410, detail="Invite code has expired")

    invite.status = BetaInviteStatus.accepted
    invite.accepted_by_user_id = user_id
    invite.accepted_at = now
    await db.commit()
    await db.refresh(invite)

    logger.info("beta_invite_redeemed code=%s user_id=%s wave=%d", body.code, user_id, invite.wave)
    record_beta_invite_redeemed(invite.wave)
    return InviteResponse.model_validate(invite)


# ── authenticated user: feedback ──────────────────────────────────────────────

@router.post("/feedback", response_model=FeedbackResponse, status_code=201)
async def submit_feedback(
    body: SubmitFeedbackRequest,
    request: Request,
    claims: dict[str, Any] = Depends(require_active_auth),
    db: AsyncSession = Depends(get_db_session),
) -> FeedbackResponse:
    """Submit beta feedback (any authenticated user)."""
    user_id = claims.get("sub")

    feedback = BetaFeedback(
        user_id=user_id,
        wave=body.wave,
        category=body.category,
        rating=body.rating,
        message=body.message,
        app_version=body.app_version,
        os_version=body.os_version,
        device_model=body.device_model,
        session_id=body.session_id,
    )
    db.add(feedback)
    await db.commit()
    await db.refresh(feedback)

    logger.info(
        "beta_feedback_submitted user_id=%s wave=%d category=%s rating=%s",
        user_id, body.wave, body.category.value, body.rating,
    )
    return FeedbackResponse.model_validate(feedback)


# ── admin: stats ──────────────────────────────────────────────────────────────

@router.get("/stats/{wave}", response_model=BetaStatsResponse)
async def get_wave_stats(
    wave: int,
    request: Request,
    claims: dict[str, Any] = Depends(require_admin_auth),
    db: AsyncSession = Depends(get_db_session),
) -> BetaStatsResponse:
    """Beta testing statistics for a specific wave (admin only)."""
    if not 1 <= wave <= 4:
        raise HTTPException(status_code=400, detail="Wave must be 1-4")

    total_invites = await db.scalar(
        select(sa_func.count(BetaInvite.id)).where(BetaInvite.wave == wave)
    ) or 0
    accepted_invites = await db.scalar(
        select(sa_func.count(BetaInvite.id)).where(
            BetaInvite.wave == wave, BetaInvite.status == BetaInviteStatus.accepted
        )
    ) or 0
    pending_invites = await db.scalar(
        select(sa_func.count(BetaInvite.id)).where(
            BetaInvite.wave == wave, BetaInvite.status == BetaInviteStatus.pending
        )
    ) or 0
    total_feedback = await db.scalar(
        select(sa_func.count(BetaFeedback.id)).where(BetaFeedback.wave == wave)
    ) or 0

    # Count feedback per category
    cat_result = await db.execute(
        select(BetaFeedback.category, sa_func.count(BetaFeedback.id))
        .where(BetaFeedback.wave == wave)
        .group_by(BetaFeedback.category)
    )
    feedback_by_category = {row[0].value: row[1] for row in cat_result.all()}

    return BetaStatsResponse(
        wave=wave,
        total_invites=total_invites,
        accepted_invites=accepted_invites,
        pending_invites=pending_invites,
        total_feedback=total_feedback,
        feedback_by_category=feedback_by_category,
    )
