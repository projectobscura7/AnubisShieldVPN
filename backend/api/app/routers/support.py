import logging
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import require_active_auth, require_admin_auth
from app.database import get_db_session
from app.db_models import SupportTicket, SupportTicketStatus
from app.monitoring import (
    record_support_ticket_event,
    record_support_ticket_resolution_seconds,
    set_support_ticket_status_counts,
)
from app.schemas import (
    SupportTicketCreateRequest,
    SupportTicketCreateResponse,
    SupportTicketSummary,
    SupportTicketUpdateRequest,
)
from app.security_controls import client_ip_from_request, log_audit_event

user_router = APIRouter(prefix="/v1/support", tags=["support"])
admin_router = APIRouter(prefix="/v1/admin/support", tags=["admin-support"])
logger = logging.getLogger("anubis.api.support")


async def _refresh_support_ticket_metrics(db: AsyncSession) -> None:
    result = await db.execute(
        select(SupportTicket.status, func.count(SupportTicket.id)).group_by(SupportTicket.status)
    )
    counts = {status.value: count for status, count in result.all()}
    set_support_ticket_status_counts(
        open_count=int(counts.get("open", 0)),
        triaged_count=int(counts.get("triaged", 0)),
        resolved_count=int(counts.get("resolved", 0)),
    )


@user_router.post("/tickets", response_model=SupportTicketCreateResponse, status_code=201)
async def create_support_ticket(
    payload: SupportTicketCreateRequest,
    request: Request,
    claims: dict[str, Any] = Depends(require_active_auth),
    db: AsyncSession = Depends(get_db_session),
) -> SupportTicketCreateResponse:
    request_id = getattr(getattr(request, "state", None), "request_id", "n/a")
    user_id = claims["sub"]
    email = claims["email"]

    ticket = SupportTicket(
        user_id=user_id,
        email=email,
        category=payload.category.strip().lower(),
        subject=payload.subject.strip(),
        message=payload.message.strip(),
        device_id=payload.device_id,
        session_id=payload.session_id,
        request_id=payload.request_id,
        app_version=payload.app_version,
    )
    db.add(ticket)
    await db.commit()
    await db.refresh(ticket)
    await _refresh_support_ticket_metrics(db)
    record_support_ticket_event("created")

    client_ip = client_ip_from_request(request)
    logger.info("support_ticket_created ticket_id=%s user_id=%s request_id=%s", ticket.id, user_id, request_id)
    log_audit_event(
        action="support.ticket.create",
        result="success",
        request_id=request_id,
        user_id=user_id,
        device_id=payload.device_id,
        ip=client_ip,
    )

    return SupportTicketCreateResponse(
        ticket_id=ticket.id,
        status=ticket.status.value,
        created_at=ticket.created_at,
    )


@user_router.get("/tickets/me", response_model=list[SupportTicketSummary])
async def list_my_support_tickets(
    request: Request,
    claims: dict[str, Any] = Depends(require_active_auth),
    db: AsyncSession = Depends(get_db_session),
    limit: int = 20,
) -> list[SupportTicketSummary]:
    request_id = getattr(getattr(request, "state", None), "request_id", "n/a")
    user_id = claims["sub"]

    query = (
        select(SupportTicket)
        .where(SupportTicket.user_id == user_id)
        .order_by(SupportTicket.created_at.desc())
        .limit(limit)
    )
    result = await db.execute(query)
    rows = result.scalars().all()

    logger.info(
        "support_tickets_my_list count=%s user_id=%s request_id=%s",
        len(rows),
        user_id,
        request_id,
    )

    return [
        SupportTicketSummary(
            id=row.id,
            user_id=row.user_id,
            email=row.email,
            category=row.category,
            subject=row.subject,
            message=row.message,
            device_id=row.device_id,
            session_id=row.session_id,
            request_id=row.request_id,
            app_version=row.app_version,
            status=row.status.value,
            created_at=row.created_at,
            updated_at=row.updated_at,
        )
        for row in rows
    ]


@admin_router.get("/tickets", response_model=list[SupportTicketSummary])
async def list_support_tickets(
    request: Request,
    claims: dict[str, Any] = Depends(require_admin_auth),
    db: AsyncSession = Depends(get_db_session),
    status: str | None = None,
    limit: int = 100,
) -> list[SupportTicketSummary]:
    request_id = getattr(getattr(request, "state", None), "request_id", "n/a")
    admin_id = claims.get("sub", "unknown")

    query = select(SupportTicket).order_by(SupportTicket.created_at.desc()).limit(limit)
    if status:
        try:
            status_filter = SupportTicketStatus(status)
        except ValueError as error:
            raise HTTPException(status_code=400, detail=f"Invalid status: {status}") from error
        query = query.where(SupportTicket.status == status_filter)

    result = await db.execute(query)
    rows = result.scalars().all()

    logger.info(
        "support_tickets_listed count=%s status=%s admin_id=%s request_id=%s",
        len(rows),
        status,
        admin_id,
        request_id,
    )
    log_audit_event(
        action="support.ticket.list",
        result="success",
        request_id=request_id,
        user_id=admin_id,
        ip=client_ip_from_request(request),
    )

    return [
        SupportTicketSummary(
            id=row.id,
            user_id=row.user_id,
            email=row.email,
            category=row.category,
            subject=row.subject,
            message=row.message,
            device_id=row.device_id,
            session_id=row.session_id,
            request_id=row.request_id,
            app_version=row.app_version,
            status=row.status.value,
            created_at=row.created_at,
            updated_at=row.updated_at,
        )
        for row in rows
    ]


@admin_router.patch("/tickets/{ticket_id}", response_model=SupportTicketSummary)
async def update_support_ticket(
    ticket_id: str,
    payload: SupportTicketUpdateRequest,
    request: Request,
    claims: dict[str, Any] = Depends(require_admin_auth),
    db: AsyncSession = Depends(get_db_session),
) -> SupportTicketSummary:
    request_id = getattr(getattr(request, "state", None), "request_id", "n/a")
    admin_id = claims.get("sub", "unknown")

    query = await db.execute(select(SupportTicket).where(SupportTicket.id == ticket_id))
    ticket = query.scalar_one_or_none()
    if ticket is None:
        raise HTTPException(status_code=404, detail="Support ticket not found")

    if payload.status is not None:
        previous_status = ticket.status
        ticket.status = SupportTicketStatus(payload.status)
        if ticket.status == SupportTicketStatus.resolved:
            ticket.resolved_at = datetime.now(timezone.utc)
            created_at = ticket.created_at
            resolved_at = ticket.resolved_at
            if created_at.tzinfo is None:
                created_at = created_at.replace(tzinfo=timezone.utc)
            if resolved_at is not None:
                if resolved_at.tzinfo is None:
                    resolved_at = resolved_at.replace(tzinfo=timezone.utc)
                record_support_ticket_resolution_seconds((resolved_at - created_at).total_seconds())
        if previous_status != ticket.status:
            record_support_ticket_event("status_changed")
    if payload.admin_notes is not None:
        ticket.admin_notes = payload.admin_notes.strip() or None

    await db.commit()
    await db.refresh(ticket)
    await _refresh_support_ticket_metrics(db)

    logger.info(
        "support_ticket_updated ticket_id=%s status=%s admin_id=%s request_id=%s",
        ticket_id,
        ticket.status.value,
        admin_id,
        request_id,
    )
    log_audit_event(
        action="support.ticket.update",
        result="success",
        request_id=request_id,
        user_id=admin_id,
        reason=f"ticket_id={ticket_id}",
        ip=client_ip_from_request(request),
    )

    return SupportTicketSummary(
        id=ticket.id,
        user_id=ticket.user_id,
        email=ticket.email,
        category=ticket.category,
        subject=ticket.subject,
        message=ticket.message,
        device_id=ticket.device_id,
        session_id=ticket.session_id,
        request_id=ticket.request_id,
        app_version=ticket.app_version,
        status=ticket.status.value,
        created_at=ticket.created_at,
        updated_at=ticket.updated_at,
    )
