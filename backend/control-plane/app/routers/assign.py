import logging

from fastapi import APIRouter, Depends, HTTPException
from fastapi import Request
from sqlalchemy import asc, desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db_session
from app.db_models import AssignmentStatus, Node, NodeAssignment, NodeHealthSample, NodeStatus
from app.schemas import AssignmentRequest, AssignmentResponse

router = APIRouter(prefix="/v1/assignments", tags=["assignments"])
logger = logging.getLogger("anubis.control_plane.assign")


@router.post("")
async def assign_node(
    payload: AssignmentRequest,
    request: Request,
    db: AsyncSession = Depends(get_db_session),
) -> AssignmentResponse:
    """Assign a node for tunnel session with region preference and load/latency weighting."""
    request_id = getattr(getattr(request, "state", None), "request_id", "n/a")
    
    query = select(Node).where(Node.status == NodeStatus.healthy)
    if payload.preferred_region:
        query = query.where(Node.region == payload.preferred_region)

    node_rows = await db.execute(query)
    candidates = node_rows.scalars().all()

    if not candidates and payload.preferred_region:
        logger.info(
            "assignment_fallback no_nodes_in_region device_id=%s region=%s request_id=%s — falling back to any healthy node",
            payload.device_id,
            payload.preferred_region,
            request_id,
        )
        fallback_query = select(Node).where(Node.status == NodeStatus.healthy)
        fallback_rows = await db.execute(fallback_query)
        candidates = fallback_rows.scalars().all()

    if not candidates:
        logger.warning(
            "assignment_issue no_healthy_nodes device_id=%s region=%s request_id=%s",
            payload.device_id,
            payload.preferred_region,
            request_id,
        )
        raise HTTPException(status_code=503, detail="No healthy nodes available")

    node = await _select_best_node(db, candidates)

    assignment = NodeAssignment(
        external_device_id=payload.device_id,
        node_id=node.id,
        assigned_region=node.region,
        status=AssignmentStatus.issued,
    )
    db.add(assignment)
    node.active_sessions += 1
    await db.commit()
    await db.refresh(assignment)

    logger.info(
        "assignment_issue assigned assignment_id=%s device_id=%s node_id=%s region=%s request_id=%s",
        assignment.id,
        payload.device_id,
        node.id,
        node.region,
        request_id,
    )

    return AssignmentResponse(
        assignment_id=assignment.id,
        region=node.region,
        node_id=node.id,
        endpoint=node.endpoint,
        server_public_key=node.public_key,
    )


async def _select_best_node(db: AsyncSession, candidates: list[Node]) -> Node:
    """Select best node from candidates based on load and recent latency metrics."""
    if len(candidates) == 1:
        return candidates[0]

    best_node = None
    best_score = float('inf')

    for node in candidates:
        health_query = await db.execute(
            select(NodeHealthSample)
            .where(NodeHealthSample.node_id == node.id)
            .order_by(desc(NodeHealthSample.created_at))
            .limit(10)
        )
        samples = health_query.scalars().all()

        if not samples:
            avg_latency = 0
            avg_loss = 0
            avg_load = node.active_sessions / node.max_sessions * 100
        else:
            avg_latency = sum(s.latency_ms for s in samples) / len(samples)
            avg_loss = sum(s.packet_loss_percent for s in samples) / len(samples)
            avg_load = sum(s.load_percent for s in samples) / len(samples)

        score = (
            (node.active_sessions / node.max_sessions * 1000)
            + (avg_latency / 100)
            + (avg_loss * 500)
        )

        if score < best_score:
            best_score = score
            best_node = node

    return best_node or candidates[0]
