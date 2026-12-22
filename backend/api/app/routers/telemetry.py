import logging
from typing import Any

import httpx
from fastapi import APIRouter, Depends, HTTPException
from fastapi import Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import require_active_auth
from app.config import settings
from app.database import get_db_session
from app.db_models import TunnelSession
from app.schemas import (
    TelemetryMetricsRequest,
    TelemetryMetricsResponse,
    NodeQualityScoreResponse,
)
from app.security_controls import client_ip_from_request, log_audit_event

router = APIRouter(prefix="/v1/telemetry", tags=["telemetry"])
logger = logging.getLogger("anubis.api.telemetry")


@router.post("/metrics", response_model=TelemetryMetricsResponse)
async def submit_telemetry_metrics(
    payload: TelemetryMetricsRequest,
    request: Request,
    claims: dict[str, Any] = Depends(require_active_auth),
    db: AsyncSession = Depends(get_db_session),
) -> TelemetryMetricsResponse:
    """Submit network quality metrics for smart rebind decisions.
    
    Mobile client submits periodic metrics about connection quality:
    - latency_ms: RTT to the VPN endpoint
    - packet_loss_percent: Detected packet loss
    - load_percent: Session resource utilization
    
    These metrics are stored in control-plane for quality scoring and
    guide smart rebind decisions when connection degrades.
    """
    request_id = getattr(getattr(request, "state", None), "request_id", "n/a")
    user_id = claims["sub"]
    client_ip = client_ip_from_request(request)
    
    # Verify session ownership
    session_query = await db.execute(
        select(TunnelSession).where(TunnelSession.id == payload.session_id)
    )
    session = session_query.scalar_one_or_none()
    
    if session is None:
        logger.warning(
            "telemetry_submit session_not_found session_id=%s request_id=%s",
            payload.session_id,
            request_id,
        )
        raise HTTPException(status_code=404, detail="Session not found")
    
    # Forward metrics to control-plane for storage
    try:
        async with httpx.AsyncClient(base_url=settings.control_plane_url, timeout=3.0) as client:
            health_response = await client.post(
                "/v1/telemetry/health",
                json={
                    "node_id": payload.node_id,
                    "latency_ms": payload.latency_ms,
                    "packet_loss_percent": payload.packet_loss_percent,
                    "load_percent": payload.load_percent,
                },
                headers={"X-Request-ID": request_id},
            )
            health_response.raise_for_status()
    except httpx.HTTPError as exc:
        logger.warning(
            "telemetry_submit control_plane_unavailable session_id=%s node_id=%s request_id=%s",
            payload.session_id,
            payload.node_id,
            request_id,
        )
        # Don't fail if control-plane is down, just log
        log_audit_event(
            action="telemetry.submit",
            result="partial_failure",
            request_id=request_id,
            user_id=user_id,
            session_id=payload.session_id,
            ip=client_ip,
            reason="control_plane_unreachable",
        )
    
    logger.debug(
        "telemetry_submit recorded session_id=%s node_id=%s latency=%sms loss=%s%% request_id=%s",
        payload.session_id,
        payload.node_id,
        payload.latency_ms,
        payload.packet_loss_percent,
        request_id,
    )
    
    log_audit_event(
        action="telemetry.submit",
        result="success",
        request_id=request_id,
        user_id=user_id,
        session_id=payload.session_id,
        ip=client_ip,
    )
    
    return TelemetryMetricsResponse(
        status="received",
        message="Telemetry metrics recorded",
    )


@router.get("/nodes/quality")
async def get_node_quality_scores(
    region: str | None = None,
    request: Request = None,
    claims: dict[str, Any] = Depends(require_active_auth),
) -> dict[str, list[NodeQualityScoreResponse]]:
    """Fetch quality scores for all available nodes (or by region).
    
    Mobile client uses this to make informed rebind decisions:
    - Identifies nodes with degraded performance
    - Selects best alternative node for rebind
    - Improves session stability on poor networks
    
    Quality score = f(latency, packet_loss, load):
    - Lower score = better performance
    - Used by mobile for smart rebind thresholds
    """
    request_id = getattr(getattr(request.state if request else None, "request_id", None), "n/a")
    user_id = claims["sub"]
    
    try:
        async with httpx.AsyncClient(base_url=settings.control_plane_url, timeout=3.0) as client:
            params = {"region": region} if region else {}
            quality_response = await client.get(
                "/v1/telemetry/nodes/quality",
                params=params,
                headers={"X-Request-ID": request_id},
            )
            quality_response.raise_for_status()
            data = quality_response.json()
            return data
    except httpx.HTTPError as exc:
        logger.warning(
            "quality_scores_fetch control_plane_unavailable user_id=%s region=%s request_id=%s",
            user_id,
            region or "all",
            request_id,
        )
        raise HTTPException(
            status_code=503,
            detail="Unable to fetch quality scores from control-plane",
        ) from exc
