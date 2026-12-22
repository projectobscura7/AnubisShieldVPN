import logging

from fastapi import APIRouter, Depends
from fastapi import Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db_session
from app.db_models import Node
from app.schemas import NodeSummary

router = APIRouter(prefix="/v1/nodes", tags=["nodes"])
logger = logging.getLogger("anubis.control_plane.nodes")


@router.get("")
async def list_nodes(
    request: Request,
    db: AsyncSession = Depends(get_db_session),
) -> dict[str, list[NodeSummary]]:
    rows = await db.execute(select(Node).order_by(Node.region.asc(), Node.name.asc()))
    nodes = rows.scalars().all()

    request_id = getattr(getattr(request, "state", None), "request_id", "n/a")
    logger.info("nodes_list count=%s request_id=%s", len(nodes), request_id)

    return {
        "nodes": [
            NodeSummary(
                id=node.id,
                name=node.name,
                region=node.region,
                status=node.status.value,
                endpoint=node.endpoint,
                max_sessions=node.max_sessions,
                active_sessions=node.active_sessions,
            )
            for node in nodes
        ]
    }
