import logging
from typing import Any

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request

from app.auth import require_active_auth
from app.config import settings
from app.schemas import ApiNodeListResponse, ApiNodeSummary

router = APIRouter(prefix="/v1/nodes", tags=["nodes"])
logger = logging.getLogger("anubis.api.nodes")


@router.get("", response_model=ApiNodeListResponse)
async def list_nodes(
    request: Request,
    _: dict[str, Any] = Depends(require_active_auth),
) -> ApiNodeListResponse:
    request_id = getattr(getattr(request, "state", None), "request_id", "n/a")
    try:
        async with httpx.AsyncClient(base_url=settings.control_plane_url, timeout=5.0) as client:
            response = await client.get(
                "/v1/nodes",
                headers={"X-Request-ID": request_id},
            )
            response.raise_for_status()
            payload = response.json()
    except httpx.HTTPError as exc:
        logger.warning("nodes_list control_plane_unavailable request_id=%s", request_id)
        raise HTTPException(status_code=503, detail="Control-plane unavailable") from exc

    rows = payload.get("nodes", []) if isinstance(payload, dict) else []
    nodes = [ApiNodeSummary.model_validate(row) for row in rows]
    return ApiNodeListResponse(nodes=nodes)