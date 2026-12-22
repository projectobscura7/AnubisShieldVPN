import logging
from datetime import datetime, timezone
from typing import Any

import httpx
from fastapi import APIRouter, Depends, HTTPException
from fastapi import Request
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import require_active_auth
from app.config import settings
from app.database import get_db_session
from app.db_models import Device, TunnelSession, User
from app.monitoring import record_first_connection_ttv_seconds, record_onboarding_step
from app.schemas import SessionCreateRequest, SessionCreateResponse, SessionRebindRequest, SessionRebindResponse
from app.security_controls import client_ip_from_request, log_audit_event

router = APIRouter(prefix="/v1/sessions", tags=["sessions"])
logger = logging.getLogger("anubis.api.sessions")


@router.post("", response_model=SessionCreateResponse)
async def create_session(
    payload: SessionCreateRequest,
    request: Request,
    claims: dict[str, Any] = Depends(require_active_auth),
    db: AsyncSession = Depends(get_db_session),
) -> SessionCreateResponse:
    request_id = getattr(getattr(request, "state", None), "request_id", "n/a")
    client_ip = client_ip_from_request(request)
    user_id = claims["sub"]
    device_query = await db.execute(
        select(Device).where(Device.external_device_id == payload.device_id)
    )
    device = device_query.scalar_one_or_none()
    if device is None:
        logger.warning(
            "session_create device_not_found device_id=%s request_id=%s",
            payload.device_id,
            request_id,
        )
        log_audit_event(
            action="session.create",
            result="denied",
            request_id=request_id,
            user_id=user_id,
            device_id=payload.device_id,
            ip=client_ip,
            reason="device_not_registered",
        )
        raise HTTPException(status_code=404, detail="Device not registered")
    if device.user_id != user_id:
        logger.warning(
            "session_create device_ownership_denied device_id=%s owner_id=%s requester_id=%s request_id=%s",
            payload.device_id,
            device.user_id,
            user_id,
            request_id,
        )
        log_audit_event(
            action="session.create",
            result="denied",
            request_id=request_id,
            user_id=user_id,
            device_id=payload.device_id,
            ip=client_ip,
            reason="device_ownership_validation_failed",
        )
        raise HTTPException(status_code=403, detail="Device ownership validation failed")

    first_session_count_query = await db.execute(
        select(func.count(TunnelSession.id))
        .join(Device, TunnelSession.device_id == Device.id)
        .where(Device.user_id == user_id)
    )
    had_previous_sessions = int(first_session_count_query.scalar_one() or 0) > 0

    user_query = await db.execute(select(User).where(User.id == user_id))
    user = user_query.scalar_one_or_none()

    region = payload.preferred_region or "de"
    try:
        async with httpx.AsyncClient(base_url=settings.control_plane_url, timeout=5.0) as client:
            assignment_response = await client.post(
                "/v1/assignments",
                json={
                    "device_id": payload.device_id,
                    "preferred_region": region,
                },
                headers={"X-Request-ID": request_id},
            )
            assignment_response.raise_for_status()
            assignment = assignment_response.json()
    except httpx.HTTPError as exc:
        if not had_previous_sessions:
            record_onboarding_step("first_vpn_connection", "failure")
        logger.warning(
            "session_create control_plane_unavailable device_id=%s region=%s request_id=%s",
            payload.device_id,
            region,
            request_id,
        )
        log_audit_event(
            action="session.create",
            result="failure",
            request_id=request_id,
            user_id=user_id,
            device_id=payload.device_id,
            ip=client_ip,
            reason="control_plane_unavailable",
        )
        raise HTTPException(status_code=503, detail="Control-plane unavailable") from exc

    session = TunnelSession(
        device_id=device.id,
        assigned_region=assignment["region"],
        endpoint=assignment["endpoint"],
        server_public_key=assignment["server_public_key"],
        client_private_key=device.private_key,
        client_address="10.12.0.5/32",
        dns_csv="1.1.1.1,8.8.8.8",
    )
    db.add(session)
    await db.commit()
    await db.refresh(session)

    logger.info(
        "session_create issued session_id=%s device_id=%s region=%s endpoint=%s request_id=%s",
        session.id,
        payload.device_id,
        session.assigned_region,
        session.endpoint,
        request_id,
    )
    log_audit_event(
        action="session.create",
        result="success",
        request_id=request_id,
        user_id=user_id,
        device_id=payload.device_id,
        session_id=session.id,
        ip=client_ip,
    )
    if not had_previous_sessions:
        record_onboarding_step("first_vpn_connection", "success")
        if user is not None and user.created_at is not None:
            created_at = user.created_at
            if created_at.tzinfo is None:
                created_at = created_at.replace(tzinfo=timezone.utc)
            ttv_seconds = (datetime.now(timezone.utc) - created_at).total_seconds()
            record_first_connection_ttv_seconds(ttv_seconds)

    return SessionCreateResponse(
        session_id=session.id,
        assigned_region=session.assigned_region,
        endpoint=session.endpoint,
        server_public_key=session.server_public_key,
        client_private_key=session.client_private_key,
        client_address=session.client_address,
        dns=["1.1.1.1", "8.8.8.8"],
    )


@router.post("/{session_id}/rebind", response_model=SessionRebindResponse)
async def rebind_session(
    session_id: str,
    payload: SessionRebindRequest,
    request: Request,
    claims: dict[str, Any] = Depends(require_active_auth),
    db: AsyncSession = Depends(get_db_session),
) -> SessionRebindResponse:
    """Rebind a tunnel session to a new node (automatic failover)."""
    request_id = getattr(getattr(request, "state", None), "request_id", "n/a")
    client_ip = client_ip_from_request(request)
    user_id = claims["sub"]

    session_query = await db.execute(
        select(TunnelSession).where(TunnelSession.id == session_id)
    )
    session = session_query.scalar_one_or_none()
    if session is None:
        logger.warning(
            "session_rebind session_not_found session_id=%s request_id=%s",
            session_id,
            request_id,
        )
        log_audit_event(
            action="session.rebind",
            result="denied",
            request_id=request_id,
            user_id=user_id,
            session_id=session_id,
            ip=client_ip,
            reason="session_not_found",
        )
        raise HTTPException(status_code=404, detail="Session not found")

    device_query = await db.execute(select(Device).where(Device.id == session.device_id))
    device = device_query.scalar_one_or_none()
    if device is None or device.user_id != user_id:
        logger.warning(
            "session_rebind unauthorized session_id=%s device_id=%s request_id=%s",
            session_id,
            session.device_id,
            request_id,
        )
        log_audit_event(
            action="session.rebind",
            result="denied",
            request_id=request_id,
            user_id=user_id,
            session_id=session_id,
            ip=client_ip,
            reason="unauthorized",
        )
        raise HTTPException(status_code=403, detail="Unauthorized to rebind this session")

    region = payload.preferred_region or session.assigned_region
    try:
        async with httpx.AsyncClient(base_url=settings.control_plane_url, timeout=5.0) as client:
            assignment_response = await client.post(
                "/v1/assignments",
                json={
                    "device_id": device.external_device_id,
                    "preferred_region": region,
                },
                headers={"X-Request-ID": request_id},
            )
            assignment_response.raise_for_status()
            assignment = assignment_response.json()
    except httpx.HTTPError as exc:
        logger.warning(
            "session_rebind control_plane_unavailable session_id=%s device_id=%s request_id=%s",
            session_id,
            device.external_device_id,
            request_id,
        )
        log_audit_event(
            action="session.rebind",
            result="failure",
            request_id=request_id,
            user_id=user_id,
            device_id=device.external_device_id,
            session_id=session_id,
            ip=client_ip,
            reason="control_plane_unavailable",
        )
        raise HTTPException(status_code=503, detail="Control-plane unavailable") from exc

    session.assigned_region = assignment["region"]
    session.endpoint = assignment["endpoint"]
    session.server_public_key = assignment["server_public_key"]
    await db.commit()
    await db.refresh(session)

    logger.info(
        "session_rebind success session_id=%s device_id=%s old_region=%s new_region=%s endpoint=%s request_id=%s",
        session.id,
        device.external_device_id,
        session.assigned_region,
        assignment["region"],
        assignment["endpoint"],
        request_id,
    )
    log_audit_event(
        action="session.rebind",
        result="success",
        request_id=request_id,
        user_id=user_id,
        device_id=device.external_device_id,
        session_id=session.id,
        ip=client_ip,
    )

    return SessionRebindResponse(
        session_id=session.id,
        assigned_region=session.assigned_region,
        endpoint=session.endpoint,
        server_public_key=session.server_public_key,
        client_address=session.client_address,
        client_private_key=session.client_private_key,
        dns=["1.1.1.1", "8.8.8.8"],
        rebind_reason="node_unhealthy",
    )
