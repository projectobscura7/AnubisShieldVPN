import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi import Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db_session
from app.db_models import Node, NodeHealthSample, NodeStatus
from app.schemas import HealthCheckRequest, HealthCheckResponse

router = APIRouter(prefix="/v1/health", tags=["health"])
logger = logging.getLogger("anubis.control_plane.health")


@router.post("")
async def ingest_health(
    payload: HealthCheckRequest,
    request: Request,
    db: AsyncSession = Depends(get_db_session),
) -> HealthCheckResponse:
    """Ingest health check from a node and update node status."""
    request_id = getattr(getattr(request, "state", None), "request_id", "n/a")
    
    node_query = await db.execute(select(Node).where(Node.id == payload.node_id))
    node = node_query.scalar_one_or_none()
    if node is None:
        logger.warning(
            "health_ingest node_not_found node_id=%s request_id=%s",
            payload.node_id,
            request_id,
        )
        raise HTTPException(status_code=404, detail="Node not found")

    sample = NodeHealthSample(
        node_id=node.id,
        latency_ms=payload.latency_ms,
        packet_loss_percent=payload.packet_loss_percent,
        load_percent=payload.load_percent,
    )
    db.add(sample)

    old_status = node.status
    if payload.packet_loss_percent > 10 or payload.latency_ms > 5000:
        node.status = NodeStatus.degraded
    elif payload.packet_loss_percent > 0 or payload.latency_ms > 2000:
        node.status = NodeStatus.healthy
    else:
        node.status = NodeStatus.healthy

    await db.commit()

    if old_status != node.status:
        logger.info(
            "health_ingest status_changed node_id=%s old_status=%s new_status=%s latency_ms=%d packet_loss=%d request_id=%s",
            payload.node_id,
            old_status,
            node.status,
            payload.latency_ms,
            payload.packet_loss_percent,
            request_id,
        )
    else:
        logger.debug(
            "health_ingest sampled node_id=%s status=%s latency_ms=%d packet_loss=%d load=%d request_id=%s",
            payload.node_id,
            node.status,
            payload.latency_ms,
            payload.packet_loss_percent,
            payload.load_percent,
            request_id,
        )

    return HealthCheckResponse(
        node_id=node.id,
        status=node.status.value,
        message="Health check recorded",
    )
