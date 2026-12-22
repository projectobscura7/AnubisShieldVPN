import logging
from typing import Any
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from fastapi import Request
from sqlalchemy import select, and_, desc
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import require_admin_auth
from app.database import get_db_session
from app.db_models import AdminIncident, AdminOperationLog, IncidentSeverity, IncidentStatus
from app.security_controls import client_ip_from_request, log_audit_event

router = APIRouter(prefix="/v1/admin", tags=["admin"])
logger = logging.getLogger("anubis.api.admin")


class AdminIncidentRequest:
    """Request model for incident creation/update (stub)."""
    title: str
    description: str
    severity: str = "warning"
    affected_service: str | None = None


class AdminIncidentResponse:
    """Response model for incidents."""
    id: str
    title: str
    description: str
    severity: str
    status: str
    affected_service: str | None
    detected_at: datetime
    resolved_at: datetime | None
    created_by: str | None
    assigned_to: str | None
    created_at: datetime
    updated_at: datetime


@router.get("/incidents", response_model=list[dict[str, Any]])
async def list_incidents(
    request: Request,
    admin_claims: dict[str, Any] = Depends(require_admin_auth),
    db: AsyncSession = Depends(get_db_session),
    status: str | None = None,
    severity: str | None = None,
    limit: int = 50,
) -> list[dict[str, Any]]:
    """List incidents for admin dashboard.
    
    Filters:
    - status: open, investigating, resolved, dismissed
    - severity: info, warning, critical
    
    Returns most recent incidents first (default limit 50).
    """
    request_id = getattr(getattr(request, "state", None), "request_id", "n/a")
    admin_id = admin_claims.get("sub", "unknown")
    client_ip = client_ip_from_request(request)
    
    query = select(AdminIncident).order_by(desc(AdminIncident.created_at))
    
    filters = []
    if status:
        try:
            status_enum = IncidentStatus[status]
            filters.append(AdminIncident.status == status_enum)
        except KeyError:
            logger.warning(
                "list_incidents invalid_status=%s request_id=%s",
                status,
                request_id,
            )
            raise HTTPException(status_code=400, detail=f"Invalid status: {status}")
    
    if severity:
        try:
            severity_enum = IncidentSeverity[severity]
            filters.append(AdminIncident.severity == severity_enum)
        except KeyError:
            logger.warning(
                "list_incidents invalid_severity=%s request_id=%s",
                severity,
                request_id,
            )
            raise HTTPException(status_code=400, detail=f"Invalid severity: {severity}")
    
    if filters:
        query = query.where(and_(*filters))
    
    query = query.limit(limit)
    result = await db.execute(query)
    incidents = result.scalars().all()
    
    logger.info(
        "incidents_listed count=%s status=%s severity=%s admin_id=%s request_id=%s",
        len(incidents),
        status,
        severity,
        admin_id,
        request_id,
    )
    
    log_audit_event(
        action="incidents.list",
        result="success",
        request_id=request_id,
        user_id=admin_id,
        ip=client_ip,
    )
    
    return [
        {
            "id": incident.id,
            "title": incident.title,
            "description": incident.description,
            "severity": incident.severity.value,
            "status": incident.status.value,
            "affected_service": incident.affected_service,
            "detected_at": incident.detected_at,
            "resolved_at": incident.resolved_at,
            "created_by": incident.created_by,
            "assigned_to": incident.assigned_to,
            "created_at": incident.created_at,
            "updated_at": incident.updated_at,
        }
        for incident in incidents
    ]


@router.post("/incidents", response_model=dict[str, Any])
async def create_incident(
    title: str,
    description: str,
    severity: str = "warning",
    affected_service: str | None = None,
    request: Request = None,
    admin_claims: dict[str, Any] = Depends(require_admin_auth),
    db: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    """Create new incident for operational tracking.
    
    Severity levels: info, warning, critical
    
    Use for:
    - Service outages
    - Degraded performance
    - Security events
    - Maintenance windows
    """
    request_id = getattr(getattr(request, "state", None), "request_id", "n/a") if request else "n/a"
    admin_id = admin_claims.get("sub", "unknown")
    client_ip = client_ip_from_request(request) if request else "n/a"
    
    try:
        severity_enum = IncidentSeverity[severity]
    except KeyError:
        logger.warning(
            "create_incident invalid_severity=%s admin_id=%s request_id=%s",
            severity,
            admin_id,
            request_id,
        )
        raise HTTPException(status_code=400, detail=f"Invalid severity: {severity}")
    
    incident = AdminIncident(
        title=title,
        description=description,
        severity=severity_enum,
        status=IncidentStatus.open,
        affected_service=affected_service,
        created_by=admin_id,
    )
    db.add(incident)
    await db.commit()
    await db.refresh(incident)
    
    logger.info(
        "incident_created id=%s severity=%s service=%s admin_id=%s request_id=%s",
        incident.id,
        severity,
        affected_service,
        admin_id,
        request_id,
    )
    
    log_audit_event(
        action="incident.create",
        result="success",
        request_id=request_id,
        user_id=admin_id,
        reason=f"incident_id={incident.id}",
        ip=client_ip,
    )
    
    return {
        "id": incident.id,
        "title": incident.title,
        "description": incident.description,
        "severity": incident.severity.value,
        "status": incident.status.value,
        "affected_service": incident.affected_service,
        "detected_at": incident.detected_at,
        "created_by": incident.created_by,
        "created_at": incident.created_at,
    }


@router.patch("/incidents/{incident_id}")
async def update_incident(
    incident_id: str,
    status: str | None = None,
    assigned_to: str | None = None,
    request: Request = None,
    admin_claims: dict[str, Any] = Depends(require_admin_auth),
    db: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    """Update incident status or assignment.
    
    Status transitions:
    - open → investigating → resolved/dismissed
    
    Assigning to admin for response.
    """
    request_id = getattr(getattr(request, "state", None), "request_id", "n/a") if request else "n/a"
    admin_id = admin_claims.get("sub", "unknown")
    client_ip = client_ip_from_request(request) if request else "n/a"
    
    query = select(AdminIncident).where(AdminIncident.id == incident_id)
    result = await db.execute(query)
    incident = result.scalar_one_or_none()
    
    if incident is None:
        logger.warning(
            "update_incident not_found id=%s admin_id=%s request_id=%s",
            incident_id,
            admin_id,
            request_id,
        )
        raise HTTPException(status_code=404, detail="Incident not found")
    
    if status:
        try:
            incident.status = IncidentStatus[status]
            if status == "resolved":
                incident.resolved_at = datetime.now(timezone.utc)
        except KeyError:
            logger.warning(
                "update_incident invalid_status=%s id=%s request_id=%s",
                status,
                incident_id,
                request_id,
            )
            raise HTTPException(status_code=400, detail=f"Invalid status: {status}")
    
    if assigned_to:
        incident.assigned_to = assigned_to
    
    incident.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(incident)
    
    logger.info(
        "incident_updated id=%s status=%s assigned_to=%s admin_id=%s request_id=%s",
        incident_id,
        status,
        assigned_to,
        admin_id,
        request_id,
    )
    
    log_audit_event(
        action="incident.update",
        result="success",
        request_id=request_id,
        user_id=admin_id,
        reason=f"incident_id={incident_id}",
        ip=client_ip,
    )
    
    return {
        "id": incident.id,
        "title": incident.title,
        "description": incident.description,
        "severity": incident.severity.value,
        "status": incident.status.value,
        "affected_service": incident.affected_service,
        "detected_at": incident.detected_at,
        "resolved_at": incident.resolved_at,
        "assigned_to": incident.assigned_to,
        "updated_at": incident.updated_at,
    }


@router.get("/operation-logs", response_model=list[dict[str, Any]])
async def list_operation_logs(
    request: Request,
    admin_claims: dict[str, Any] = Depends(require_admin_auth),
    db: AsyncSession = Depends(get_db_session),
    admin_filter: str | None = None,
    action_filter: str | None = None,
    limit: int = 100,
) -> list[dict[str, Any]]:
    """List admin operation audit logs for compliance.
    
    Logs all admin actions:
    - Node management (create, update, delete)
    - Incident management (create, resolve)
    - User management (suspend, unsuspend)
    - Configuration changes
    
    Most recent entries first (default limit 100).
    """
    request_id = getattr(getattr(request, "state", None), "request_id", "n/a")
    current_admin_id = admin_claims.get("sub", "unknown")
    client_ip = client_ip_from_request(request)
    
    query = select(AdminOperationLog).order_by(desc(AdminOperationLog.created_at))
    
    if admin_filter:
        query = query.where(AdminOperationLog.admin_id == admin_filter)
    
    if action_filter:
        query = query.where(AdminOperationLog.action == action_filter)
    
    query = query.limit(limit)
    result = await db.execute(query)
    logs = result.scalars().all()
    
    logger.info(
        "operation_logs_listed count=%s admin_filter=%s action_filter=%s requester=%s request_id=%s",
        len(logs),
        admin_filter,
        action_filter,
        current_admin_id,
        request_id,
    )
    
    log_audit_event(
        action="operation_logs.list",
        result="success",
        request_id=request_id,
        user_id=current_admin_id,
        ip=client_ip,
    )
    
    return [
        {
            "id": log.id,
            "admin_id": log.admin_id,
            "action": log.action,
            "resource_type": log.resource_type,
            "resource_id": log.resource_id,
            "details": log.details,
            "ip_address": log.ip_address,
            "status": log.status,
            "created_at": log.created_at,
        }
        for log in logs
    ]


async def _log_admin_action(
    db: AsyncSession,
    admin_id: str,
    action: str,
    resource_type: str,
    resource_id: str,
    details: str | None = None,
    ip_address: str | None = None,
    status: str = "success",
) -> None:
    """Helper to log admin operation to audit trail."""
    log_entry = AdminOperationLog(
        admin_id=admin_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        details=details,
        ip_address=ip_address,
        status=status,
    )
    db.add(log_entry)
    await db.commit()
