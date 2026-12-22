import logging
from typing import Any

from fastapi import APIRouter, Depends
from fastapi import Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import require_active_auth
from app.database import get_db_session
from app.db_models import Device, Platform
from app.monitoring import record_onboarding_step
from app.schemas import DeviceRegistrationRequest, DeviceRegistrationResponse
from app.security_controls import client_ip_from_request, log_audit_event
from app.wireguard import generate_wg_keypair

router = APIRouter(prefix="/v1/devices", tags=["devices"])
logger = logging.getLogger("anubis.api.devices")


@router.post("/register")
async def register_device(
    payload: DeviceRegistrationRequest,
    request: Request,
    claims: dict[str, Any] = Depends(require_active_auth),
    db: AsyncSession = Depends(get_db_session),
) -> DeviceRegistrationResponse:
    user_id = claims["sub"]
    result = await db.execute(
        select(Device).where(Device.external_device_id == payload.device_id)
    )
    existing = result.scalar_one_or_none()

    if existing is None:
        private_key, _ = generate_wg_keypair()
        record = Device(
            external_device_id=payload.device_id,
            user_id=user_id,
            platform=Platform(payload.platform),
            public_key=payload.public_key,
            private_key=private_key,
        )
        db.add(record)
        status = "registered"
    else:
        private_key, _ = generate_wg_keypair()
        existing.user_id = user_id
        existing.platform = Platform(payload.platform)
        existing.public_key = payload.public_key
        existing.private_key = private_key
        existing.is_revoked = False
        status = "updated"

    await db.commit()
    request_id = getattr(getattr(request, "state", None), "request_id", "n/a")
    client_ip = client_ip_from_request(request)
    logger.info(
        "device_register status=%s device_id=%s platform=%s request_id=%s",
        status,
        payload.device_id,
        payload.platform,
        request_id,
    )
    record_onboarding_step("device_registered", status)
    log_audit_event(
        action="device.register",
        result="success",
        request_id=request_id,
        user_id=user_id,
        device_id=payload.device_id,
        ip=client_ip,
    )
    return DeviceRegistrationResponse(device_id=payload.device_id, status=status)
