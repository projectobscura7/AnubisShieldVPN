import logging
import re
from typing import Any

import httpx
from fastapi import APIRouter, HTTPException

from app.config import settings

router = APIRouter(prefix="/v1/support-queue", tags=["support-queue"])
logger = logging.getLogger("anubis.control_plane.support_queue")


def _admin_headers() -> dict[str, str]:
    token = settings.api_admin_bearer_token.strip()
    if not token:
        return {}
    return {"Authorization": f"Bearer {token}"}


def _extract_metric_value(metrics_text: str, metric_name: str, labels: dict[str, str] | None = None) -> float:
    if labels:
        label_str = ",".join(f'{key}="{value}"' for key, value in labels.items())
        pattern = rf"^{re.escape(metric_name)}\{{{re.escape(label_str)}\}}\s+([0-9.eE+-]+)$"
    else:
        pattern = rf"^{re.escape(metric_name)}\s+([0-9.eE+-]+)$"
    match = re.search(pattern, metrics_text, re.MULTILINE)
    if not match:
        return 0.0
    return float(match.group(1))


@router.get("/tickets")
async def list_support_queue_tickets(status: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
    headers = _admin_headers()
    if not headers:
        logger.warning("support_queue_tickets skipped because admin token is not configured")
        return []
    params: dict[str, Any] = {"limit": limit}
    if status:
        params["status"] = status

    try:
        async with httpx.AsyncClient(base_url=settings.api_base_url, timeout=8.0) as client:
            response = await client.get("/v1/admin/support/tickets", headers=headers, params=params)
            response.raise_for_status()
            payload = response.json()
            if isinstance(payload, list):
                return payload
            raise HTTPException(status_code=502, detail="Unexpected support ticket payload from API")
    except httpx.HTTPStatusError as error:
        detail = f"API request failed: {error.response.status_code}"
        try:
            body = error.response.json()
            detail = body.get("error", {}).get("message", detail)
        except Exception:
            pass
        raise HTTPException(status_code=error.response.status_code, detail=detail) from error
    except httpx.HTTPError as error:
        raise HTTPException(status_code=503, detail="Support API unavailable") from error


@router.patch("/tickets/{ticket_id}")
async def update_support_queue_ticket(ticket_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    headers = _admin_headers()
    if not headers:
        raise HTTPException(status_code=503, detail="Support queue admin token is not configured")
    try:
        async with httpx.AsyncClient(base_url=settings.api_base_url, timeout=8.0) as client:
            response = await client.patch(
                f"/v1/admin/support/tickets/{ticket_id}",
                headers=headers,
                json=payload,
            )
            response.raise_for_status()
            body = response.json()
            if isinstance(body, dict):
                return body
            raise HTTPException(status_code=502, detail="Unexpected support ticket update payload from API")
    except httpx.HTTPStatusError as error:
        detail = f"API request failed: {error.response.status_code}"
        try:
            body = error.response.json()
            detail = body.get("error", {}).get("message", detail)
        except Exception:
            pass
        raise HTTPException(status_code=error.response.status_code, detail=detail) from error
    except httpx.HTTPError as error:
        raise HTTPException(status_code=503, detail="Support API unavailable") from error


@router.get("/metrics")
async def support_queue_metrics() -> dict[str, float]:
    headers = _admin_headers()
    if not headers:
        logger.warning("support_queue_metrics skipped because admin token is not configured")
        return {
            "open": 0.0,
            "triaged": 0.0,
            "resolved": 0.0,
            "avg_resolution_seconds": 0.0,
        }
    try:
        async with httpx.AsyncClient(base_url=settings.api_base_url, timeout=8.0) as client:
            response = await client.get("/metrics", headers=headers)
            response.raise_for_status()
            metrics_text = response.text
    except httpx.HTTPStatusError as error:
        raise HTTPException(status_code=error.response.status_code, detail="Unable to fetch API metrics") from error
    except httpx.HTTPError as error:
        raise HTTPException(status_code=503, detail="Support API unavailable") from error

    open_total = _extract_metric_value(
        metrics_text,
        "anubis_support_tickets_status_total",
        labels={"status": "open"},
    )
    triaged_total = _extract_metric_value(
        metrics_text,
        "anubis_support_tickets_status_total",
        labels={"status": "triaged"},
    )
    resolved_total = _extract_metric_value(
        metrics_text,
        "anubis_support_tickets_status_total",
        labels={"status": "resolved"},
    )
    resolution_sum = _extract_metric_value(metrics_text, "anubis_support_tickets_resolution_seconds_sum")
    resolution_count = _extract_metric_value(metrics_text, "anubis_support_tickets_resolution_seconds_count")
    avg_resolution_seconds = (resolution_sum / resolution_count) if resolution_count > 0 else 0.0

    return {
        "open": open_total,
        "triaged": triaged_total,
        "resolved": resolved_total,
        "avg_resolution_seconds": avg_resolution_seconds,
    }
