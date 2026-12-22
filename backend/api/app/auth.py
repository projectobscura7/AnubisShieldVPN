from typing import Any

from fastapi import Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import jwt_secret_key_chain, settings
from app.database import get_db_session
from app.db_models import User
from app.security import decode_access_token_with_key_chain, extract_bearer_token


def require_auth(request: Request) -> dict[str, Any]:
    token = extract_bearer_token(request)
    return decode_access_token_with_key_chain(
        token=token,
        secret_keys=jwt_secret_key_chain(),
        algorithm=settings.jwt_algorithm,
    )


async def require_active_auth(
    request: Request,
    db: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    claims = require_auth(request)
    user_id = claims["sub"]

    query = await db.execute(select(User).where(User.id == user_id))
    user = query.scalar_one_or_none()
    if user is None or not user.is_active:
        raise HTTPException(status_code=401, detail="User account not found or inactive")

    return claims


async def require_admin_auth(
    request: Request,
    db: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    """Require admin authentication and role check.
    
    Verifies JWT and checks for 'admin' role claim.
    """
    claims = await require_active_auth(request=request, db=db)

    # Check for admin role
    role = claims.get("role", "user")
    if role != "admin":
        raise HTTPException(status_code=403, detail="Admin role required")
    
    return claims