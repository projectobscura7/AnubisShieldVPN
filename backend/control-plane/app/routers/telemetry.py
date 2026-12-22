import logging
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from fastapi import Request
from sqlalchemy import and_, desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db_session
from app.db_models import Node, NodeHealthSample, NodeStatus
from app.schemas import (
    HealthCheckRequest,
    HealthCheckResponse,
    NodeQualityScoreResponse,
)

router = APIRouter(prefix="/v1/telemetry", tags=["telemetry"])
logger = logging.getLogger("anubis.control_plane.telemetry")


@router.post("/health", response_model=HealthCheckResponse)
async def ingest_health_metrics(
    payload: HealthCheckRequest,
    request: Request,
    db: AsyncSession = Depends(get_db_session),
) -> HealthCheckResponse:
    """Ingest health metrics from client devices for node quality scoring."""
    request_id = getattr(getattr(request, "state", None), "request_id", "n/a")
    
    # Verify node exists
    node_query = await db.execute(select(Node).where(Node.id == payload.node_id))
    node = node_query.scalar_one_or_none()
    
    if node is None:
        logger.warning(
            "telemetry_ingest node_not_found node_id=%s request_id=%s",
            payload.node_id,
            request_id,
        )
        raise HTTPException(status_code=404, detail="Node not found")
    
    # Store health sample
    health_sample = NodeHealthSample(
        node_id=node.id,
        latency_ms=payload.latency_ms,
        packet_loss_percent=payload.packet_loss_percent,
        load_percent=payload.load_percent,
    )
    db.add(health_sample)
    await db.commit()
    
    logger.info(
        "telemetry_ingest stored node_id=%s latency=%sms loss=%s%% load=%s%% request_id=%s",
        node.id,
        payload.latency_ms,
        payload.packet_loss_percent,
        payload.load_percent,
        request_id,
    )
    
    return HealthCheckResponse(
        node_id=node.id,
        status="received",
        message="Health metrics recorded",
    )


@router.get("/nodes/quality")
async def get_node_quality_scores(
    region: str | None = None,
    request: Request = None,
    db: AsyncSession = Depends(get_db_session),
) -> dict[str, list[NodeQualityScoreResponse]]:
    """Get quality scores for all available nodes (or by region) for smart rebind decisions.
    
    Quality score combines:
    - Latency: average ping time (ms)
    - Packet loss: percentage of lost packets
    - Load: session utilization percentage
    - Score: weighted composite (lower is better)
    
    Devices use this to detect degraded performance and trigger rebind to better nodes.
    """
    request_id = getattr(getattr(request, "state", None), "request_id", "n/a")
    
    # Get healthy nodes
    query = select(Node).where(Node.status == NodeStatus.healthy)
    if region:
        query = query.where(Node.region == region)
    query = query.order_by(Node.region.asc(), Node.name.asc())
    
    node_rows = await db.execute(query)
    nodes = node_rows.scalars().all()
    
    scores = []
    for node in nodes:
        # Get recent health samples (last 5 minutes)
        cutoff = datetime.utcnow() - timedelta(minutes=5)
        health_query = await db.execute(
            select(NodeHealthSample)
            .where(
                and_(
                    NodeHealthSample.node_id == node.id,
                    NodeHealthSample.created_at >= cutoff,
                )
            )
            .order_by(desc(NodeHealthSample.created_at))
            .limit(20)
        )
        samples = health_query.scalars().all()
        
        if samples:
            avg_latency = sum(s.latency_ms for s in samples) / len(samples)
            avg_loss = sum(s.packet_loss_percent for s in samples) / len(samples)
            avg_load = sum(s.load_percent for s in samples) / len(samples)
            latest_sample_time = samples[0].created_at
        else:
            avg_latency = 0
            avg_loss = 0
            avg_load = node.active_sessions / node.max_sessions * 100 if node.max_sessions > 0 else 0
            latest_sample_time = None
        
        # Composite score: latency (1x) + packet_loss (500x) + load (2x)
        quality_score = (avg_latency / 100.0) + (avg_loss * 5.0) + (avg_load / 50.0)
        
        scores.append(
            NodeQualityScoreResponse(
                node_id=node.id,
                name=node.name,
                region=node.region,
                endpoint=node.endpoint,
                avg_latency_ms=int(avg_latency),
                avg_packet_loss_percent=int(avg_loss),
                avg_load_percent=int(avg_load),
                quality_score=round(quality_score, 2),
                sample_count=len(samples),
                latest_sample_time=latest_sample_time,
            )
        )
    
    logger.info(
        "quality_scores_retrieved count=%s region=%s request_id=%s",
        len(scores),
        region or "all",
        request_id,
    )
    
    return {"node_quality_scores": scores}
