"""
Public service status page router.

Returns a structured summary of service health for use by a status page
(e.g. statuspage.io replacement, or a static page polling this endpoint).
No authentication required — intentionally public.
"""
import logging
from datetime import datetime, timezone, timedelta
from typing import Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db_session
from app.db_models import AdminIncident, IncidentSeverity, IncidentStatus

router = APIRouter(prefix="/v1/status", tags=["status"])
logger = logging.getLogger("anubis.api.status")


# ── schemas ───────────────────────────────────────────────────────────────────

class ComponentStatus(BaseModel):
    name: str
    status: str              # "operational" | "degraded" | "outage"
    description: str | None = None


class ActiveIncidentSummary(BaseModel):
    id: str
    title: str
    severity: str
    affected_service: str | None
    detected_at: datetime
    status: str


class ServiceStatusResponse(BaseModel):
    page: dict[str, str]
    overall_status: str      # "operational" | "degraded" | "major_outage"
    components: list[ComponentStatus]
    active_incidents: list[ActiveIncidentSummary]
    last_updated: datetime


# ── helpers ───────────────────────────────────────────────────────────────────

def _incident_to_component_status(
    incidents: list[AdminIncident],
    service_name: str,
) -> str:
    """Map active incidents for a service to a component status string."""
    relevant = [
        inc for inc in incidents
        if inc.affected_service and service_name.lower() in inc.affected_service.lower()
    ]
    if not relevant:
        return "operational"

    severities = {inc.severity for inc in relevant}
    if IncidentSeverity.critical in severities:
        return "outage"
    if IncidentSeverity.warning in severities:
        return "degraded"
    return "degraded"


def _overall_from_components(components: list[ComponentStatus]) -> str:
    statuses = {c.status for c in components}
    if "outage" in statuses:
        return "major_outage"
    if "degraded" in statuses:
        return "degraded"
    return "operational"


# ── endpoint ──────────────────────────────────────────────────────────────────

@router.get("", response_model=ServiceStatusResponse)
async def get_service_status(
    request: Request,
    db: AsyncSession = Depends(get_db_session),
) -> ServiceStatusResponse:
    """
    Public service status summary.

    Returns current operational status for each component plus any active incidents.
    Designed to be polled by a public status page UI with no auth.
    """
    # Fetch non-resolved incidents from the last 7 days
    cutoff = datetime.now(timezone.utc) - timedelta(days=7)
    result = await db.execute(
        select(AdminIncident).where(
            and_(
                AdminIncident.status.in_([IncidentStatus.open, IncidentStatus.investigating]),
                AdminIncident.detected_at >= cutoff,
            )
        ).order_by(AdminIncident.detected_at.desc())
    )
    active_incidents: list[AdminIncident] = list(result.scalars().all())

    # Build per-component status
    component_defs = [
        ("API",              "api",           "Authentication, tunnel sessions, billing"),
        ("Control Plane",    "control-plane", "WireGuard endpoint allocation and key management"),
        ("Database",         "database",      "User data and session persistence"),
        ("VPN Nodes",        "vpn",           "Regional WireGuard servers"),
    ]
    components = [
        ComponentStatus(
            name=name,
            status=_incident_to_component_status(active_incidents, key),
            description=desc,
        )
        for name, key, desc in component_defs
    ]

    overall = _overall_from_components(components)

    incident_summaries = [
        ActiveIncidentSummary(
            id=inc.id,
            title=inc.title,
            severity=inc.severity.value,
            affected_service=inc.affected_service,
            detected_at=inc.detected_at,
            status=inc.status.value,
        )
        for inc in active_incidents
    ]

    return ServiceStatusResponse(
        page={
            "name": "AnubisShield VPN",
            "url": "https://status.anubisshield.com",
        },
        overall_status=overall,
        components=components,
        active_incidents=incident_summaries,
        last_updated=datetime.now(timezone.utc),
    )


@router.get("/history", response_model=list[ActiveIncidentSummary])
async def get_incident_history(
    request: Request,
    days: int = 30,
    db: AsyncSession = Depends(get_db_session),
) -> list[ActiveIncidentSummary]:
    """
    Resolved incident history (last N days, default 30).

    Intentionally public — helps users see past outages.
    Days capped at 90 to limit query cost.
    """
    if days > 90:
        days = 90

    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    result = await db.execute(
        select(AdminIncident)
        .where(AdminIncident.detected_at >= cutoff)
        .order_by(AdminIncident.detected_at.desc())
        .limit(100)
    )
    incidents = result.scalars().all()

    return [
        ActiveIncidentSummary(
            id=inc.id,
            title=inc.title,
            severity=inc.severity.value,
            affected_service=inc.affected_service,
            detected_at=inc.detected_at,
            status=inc.status.value,
        )
        for inc in incidents
    ]
