import logging
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import jwt_secret_key_chain, settings
from app.database import get_db_session
from app.db_models import RefreshToken, User
from app.monitoring import record_onboarding_step, record_auth_event
from app.schemas import (
    AuthLogoutRequest,
    AuthRefreshRequest,
    AuthSignInRequest,
    AuthSignUpRequest,
    AuthTokenResponse,
)
from app.security import (
    create_access_token,
    create_refresh_token,
    decode_refresh_token_with_key_chain,
    hash_password,
    hash_token,
    verify_password,
)
from app.security_controls import AuthAttemptTracker, client_ip_from_request, log_audit_event

router = APIRouter(prefix="/v1/auth", tags=["auth"])
logger = logging.getLogger("anubis.api.auth")
_auth_attempt_tracker = AuthAttemptTracker()


async def _issue_auth_tokens(*, user: User, db: AsyncSession) -> tuple[str, str]:
    access_token = create_access_token(
        subject=user.id,
        email=user.email,
        secret_key=settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
        expire_minutes=settings.jwt_expire_minutes,
    )
    refresh_token, refresh_jti, refresh_expires_at = create_refresh_token(
        subject=user.id,
        email=user.email,
        secret_key=settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
        expire_days=settings.jwt_refresh_expire_days,
    )
    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=hash_token(refresh_token),
            jti=refresh_jti,
            expires_at=refresh_expires_at,
        )
    )
    await db.commit()
    return access_token, refresh_token


@router.post("/sign-up", response_model=AuthTokenResponse)
async def sign_up(
    payload: AuthSignUpRequest,
    request: Request,
    db: AsyncSession = Depends(get_db_session),
) -> AuthTokenResponse:
    request_id = getattr(getattr(request, "state", None), "request_id", "n/a")

    existing_query = await db.execute(select(User).where(User.email == payload.email.lower()))
    existing_user = existing_query.scalar_one_or_none()
    if existing_user is not None:
        record_onboarding_step("account_created", "conflict")
        log_audit_event(
            action="auth.sign_up",
            result="denied",
            request_id=request_id,
            reason="email_already_registered",
        )
        raise HTTPException(status_code=409, detail="Email already registered")

    user = User(
        email=payload.email.lower(),
        password_hash=hash_password(payload.password),
        is_active=True,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)

    access_token, refresh_token = await _issue_auth_tokens(user=user, db=db)

    logger.info("auth_sign_up success user_id=%s request_id=%s", user.id, request_id)
    record_onboarding_step("account_created", "success")
    record_auth_event("sign_up", "success")
    log_audit_event(
        action="auth.sign_up",
        result="success",
        request_id=request_id,
        user_id=user.id,
    )
    return AuthTokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in_seconds=settings.jwt_expire_minutes * 60,
        user_id=user.id,
        email=user.email,
    )


@router.post("/sign-in", response_model=AuthTokenResponse)
async def sign_in(
    payload: AuthSignInRequest,
    request: Request,
    db: AsyncSession = Depends(get_db_session),
) -> AuthTokenResponse:
    request_id = getattr(getattr(request, "state", None), "request_id", "n/a")
    normalized_email = payload.email.lower()
    client_ip = client_ip_from_request(request)
    identity_key = f"{normalized_email}|{client_ip}"

    lockout_remaining = await _auth_attempt_tracker.get_lockout_seconds(key=identity_key)
    if lockout_remaining > 0:
        logger.warning(
            "auth_sign_in lockout_active email=%s ip=%s remaining_seconds=%s request_id=%s",
            payload.email,
            client_ip,
            lockout_remaining,
            request_id,
        )
        log_audit_event(
            action="auth.sign_in",
            result="denied",
            request_id=request_id,
            ip=client_ip,
            reason="lockout_active",
        )
        raise HTTPException(
            status_code=429,
            detail=f"Too many failed sign-in attempts. Try again in {lockout_remaining}s",
            headers={"Retry-After": str(lockout_remaining)},
        )

    query = await db.execute(select(User).where(User.email == normalized_email))
    user = query.scalar_one_or_none()
    if user is None or not verify_password(payload.password, user.password_hash):
        new_lockout = await _auth_attempt_tracker.register_failure(
            key=identity_key,
            window_seconds=settings.auth_fail_window_seconds,
            max_attempts=settings.auth_fail_max_attempts,
            lockout_seconds=settings.auth_lockout_seconds,
        )
        logger.warning(
            "auth_sign_in invalid_credentials email=%s ip=%s lockout_seconds=%s request_id=%s",
            payload.email,
            client_ip,
            new_lockout,
            request_id,
        )
        if new_lockout > 0:
            log_audit_event(
                action="auth.sign_in",
                result="denied",
                request_id=request_id,
                ip=client_ip,
                reason="invalid_credentials_lockout_triggered",
            )
            raise HTTPException(
                status_code=429,
                detail=f"Too many failed sign-in attempts. Try again in {new_lockout}s",
                headers={"Retry-After": str(new_lockout)},
            )
        log_audit_event(
            action="auth.sign_in",
            result="denied",
            request_id=request_id,
            ip=client_ip,
            reason="invalid_credentials",
        )
        record_auth_event("sign_in", "failure")
        raise HTTPException(status_code=401, detail="Invalid email or password")

    await _auth_attempt_tracker.clear(key=identity_key)

    access_token, refresh_token = await _issue_auth_tokens(user=user, db=db)

    logger.info("auth_sign_in success user_id=%s request_id=%s", user.id, request_id)
    record_auth_event("sign_in", "success")
    log_audit_event(
        action="auth.sign_in",
        result="success",
        request_id=request_id,
        user_id=user.id,
        ip=client_ip,
    )
    return AuthTokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in_seconds=settings.jwt_expire_minutes * 60,
        user_id=user.id,
        email=user.email,
    )


@router.post("/refresh", response_model=AuthTokenResponse)
async def refresh_access_token(
    payload: AuthRefreshRequest,
    request: Request,
    db: AsyncSession = Depends(get_db_session),
) -> AuthTokenResponse:
    request_id = getattr(getattr(request, "state", None), "request_id", "n/a")
    refresh_claims = decode_refresh_token_with_key_chain(
        token=payload.refresh_token,
        secret_keys=jwt_secret_key_chain(),
        algorithm=settings.jwt_algorithm,
    )
    user_id = refresh_claims["sub"]
    refresh_jti = refresh_claims["jti"]

    query = await db.execute(
        select(RefreshToken).where(
            RefreshToken.token_hash == hash_token(payload.refresh_token),
            RefreshToken.user_id == user_id,
        )
    )
    stored_token = query.scalar_one_or_none()
    if stored_token is None:
        raise HTTPException(status_code=401, detail="Refresh token not recognized")
    if stored_token.revoked_at is not None:
        raise HTTPException(status_code=401, detail="Refresh token already revoked")
    now_utc = datetime.now(UTC)
    expires_at = stored_token.expires_at
    if expires_at.tzinfo is None:
        if expires_at <= now_utc.replace(tzinfo=None):
            raise HTTPException(status_code=401, detail="Refresh token expired")
    elif expires_at <= now_utc:
        raise HTTPException(status_code=401, detail="Refresh token expired")
    if stored_token.jti != refresh_jti:
        raise HTTPException(status_code=401, detail="Refresh token mismatch")

    user_query = await db.execute(select(User).where(User.id == user_id))
    user = user_query.scalar_one_or_none()
    if user is None or not user.is_active:
        raise HTTPException(status_code=401, detail="User account not found or inactive")

    access_token = create_access_token(
        subject=user.id,
        email=user.email,
        secret_key=settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
        expire_minutes=settings.jwt_expire_minutes,
    )
    new_refresh_token, new_jti, new_expires_at = create_refresh_token(
        subject=user.id,
        email=user.email,
        secret_key=settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
        expire_days=settings.jwt_refresh_expire_days,
    )
    replacement = RefreshToken(
        user_id=user.id,
        token_hash=hash_token(new_refresh_token),
        jti=new_jti,
        expires_at=new_expires_at,
    )
    db.add(replacement)
    await db.flush()
    stored_token.revoked_at = datetime.now(UTC)
    stored_token.replaced_by_token_id = replacement.id
    await db.commit()

    logger.info("auth_refresh success user_id=%s request_id=%s", user.id, request_id)
    log_audit_event(
        action="auth.refresh",
        result="success",
        request_id=request_id,
        user_id=user.id,
    )
    return AuthTokenResponse(
        access_token=access_token,
        refresh_token=new_refresh_token,
        expires_in_seconds=settings.jwt_expire_minutes * 60,
        user_id=user.id,
        email=user.email,
    )


@router.post("/logout")
async def logout(
    payload: AuthLogoutRequest,
    request: Request,
    db: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    request_id = getattr(getattr(request, "state", None), "request_id", "n/a")
    query = await db.execute(
        select(RefreshToken).where(RefreshToken.token_hash == hash_token(payload.refresh_token))
    )
    token_row = query.scalar_one_or_none()
    if token_row is not None and token_row.revoked_at is None:
        token_row.revoked_at = datetime.now(UTC)
        await db.commit()

    logger.info("auth_logout success request_id=%s", request_id)
    log_audit_event(
        action="auth.logout",
        result="success",
        request_id=request_id,
    )
    return {"status": "ok"}
