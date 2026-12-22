import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import require_active_auth
from app.database import get_db_session
from app.db_models import User
from app.schemas import AccountMeResponse
from app.security_controls import client_ip_from_request, log_audit_event

router = APIRouter(prefix="/v1", tags=["account"])
logger = logging.getLogger("anubis.api.account")


@router.get("/me", response_model=AccountMeResponse)
async def get_me(
    request: Request,
    claims: dict[str, Any] = Depends(require_active_auth),
    db: AsyncSession = Depends(get_db_session),
) -> AccountMeResponse:
    request_id = getattr(getattr(request, "state", None), "request_id", "n/a")
    user_id = claims["sub"]
    client_ip = client_ip_from_request(request)

    query = await db.execute(select(User).where(User.id == user_id))
    user = query.scalar_one_or_none()
    if user is None:
        logger.warning("account_me user_not_found user_id=%s request_id=%s", user_id, request_id)
        log_audit_event(
            action="account.me",
            result="denied",
            request_id=request_id,
            user_id=user_id,
            ip=client_ip,
            reason="user_not_found",
        )
        raise HTTPException(status_code=401, detail="User account not found")

    log_audit_event(
        action="account.me",
        result="success",
        request_id=request_id,
        user_id=user_id,
        ip=client_ip,
    )

    return AccountMeResponse(user_id=user.id, email=user.email, is_active=user.is_active)


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
async def delete_account(
    request: Request,
    claims: dict[str, Any] = Depends(require_active_auth),
    db: AsyncSession = Depends(get_db_session),
) -> None:
    """Delete the authenticated user's account and all associated data (GDPR right to erasure)."""
    request_id = getattr(getattr(request, "state", None), "request_id", "n/a")
    user_id = claims["sub"]
    client_ip = client_ip_from_request(request)

    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=401, detail="User account not found")

    await db.execute(delete(User).where(User.id == user_id))
    await db.commit()

    logger.info("account_deleted user_id=%s request_id=%s", user_id, request_id)
    log_audit_event(
        action="account.delete",
        result="success",
        request_id=request_id,
        user_id=user_id,
        ip=client_ip,
    )