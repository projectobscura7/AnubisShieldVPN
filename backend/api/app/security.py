import base64
import hashlib
import hmac
import os
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import HTTPException, Request
import jwt
from jwt.exceptions import PyJWTError


_PBKDF2_ITERATIONS = 120_000


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    key = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        _PBKDF2_ITERATIONS,
    )
    return "{}:{}".format(
        base64.urlsafe_b64encode(salt).decode("ascii"),
        base64.urlsafe_b64encode(key).decode("ascii"),
    )


def verify_password(password: str, password_hash: str) -> bool:
    try:
        encoded_salt, encoded_key = password_hash.split(":", maxsplit=1)
        salt = base64.urlsafe_b64decode(encoded_salt.encode("ascii"))
        expected = base64.urlsafe_b64decode(encoded_key.encode("ascii"))
    except Exception:
        return False

    current = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        _PBKDF2_ITERATIONS,
    )
    return hmac.compare_digest(current, expected)


def create_access_token(
    *,
    subject: str,
    email: str,
    secret_key: str,
    algorithm: str,
    expire_minutes: int,
) -> str:
    expires_at = datetime.now(UTC) + timedelta(minutes=expire_minutes)
    payload = {
        "typ": "access",
        "jti": uuid.uuid4().hex,
        "sub": subject,
        "email": email,
        "exp": int(expires_at.timestamp()),
        "iat": int(datetime.now(UTC).timestamp()),
    }
    return jwt.encode(payload, secret_key, algorithm=algorithm)


def create_refresh_token(
    *,
    subject: str,
    email: str,
    secret_key: str,
    algorithm: str,
    expire_days: int,
) -> tuple[str, str, datetime]:
    issued_at = datetime.now(UTC)
    expires_at = issued_at + timedelta(days=expire_days)
    jti = uuid.uuid4().hex
    payload = {
        "typ": "refresh",
        "jti": jti,
        "sub": subject,
        "email": email,
        "exp": int(expires_at.timestamp()),
        "iat": int(issued_at.timestamp()),
    }
    token = jwt.encode(payload, secret_key, algorithm=algorithm)
    return token, jti, expires_at


def decode_access_token(*, token: str, secret_key: str, algorithm: str) -> dict[str, Any]:
    return decode_access_token_with_key_chain(
        token=token,
        secret_keys=[secret_key],
        algorithm=algorithm,
    )


def decode_access_token_with_key_chain(
    *,
    token: str,
    secret_keys: list[str],
    algorithm: str,
) -> dict[str, Any]:
    payload: dict[str, Any] | None = None
    for key in secret_keys:
        if not key:
            continue
        try:
            payload = jwt.decode(token, key, algorithms=[algorithm])
            break
        except PyJWTError:
            continue

    if payload is None:
        raise HTTPException(status_code=401, detail="Invalid or expired token")

    token_type = payload.get("typ")
    if token_type not in {None, "access"}:
        raise HTTPException(status_code=401, detail="Invalid access token type")

    subject = payload.get("sub")
    email = payload.get("email")
    if not isinstance(subject, str) or not subject:
        raise HTTPException(status_code=401, detail="Invalid token subject")
    if not isinstance(email, str) or not email:
        raise HTTPException(status_code=401, detail="Invalid token email")
    return payload


def decode_refresh_token_with_key_chain(
    *,
    token: str,
    secret_keys: list[str],
    algorithm: str,
) -> dict[str, Any]:
    payload: dict[str, Any] | None = None
    for key in secret_keys:
        if not key:
            continue
        try:
            payload = jwt.decode(token, key, algorithms=[algorithm])
            break
        except PyJWTError:
            continue

    if payload is None:
        raise HTTPException(status_code=401, detail="Invalid or expired refresh token")

    token_type = payload.get("typ")
    if token_type != "refresh":
        raise HTTPException(status_code=401, detail="Invalid refresh token type")

    subject = payload.get("sub")
    email = payload.get("email")
    jti = payload.get("jti")
    if not isinstance(subject, str) or not subject:
        raise HTTPException(status_code=401, detail="Invalid refresh token subject")
    if not isinstance(email, str) or not email:
        raise HTTPException(status_code=401, detail="Invalid refresh token email")
    if not isinstance(jti, str) or not jti:
        raise HTTPException(status_code=401, detail="Invalid refresh token jti")
    return payload


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def extract_bearer_token(request: Request) -> str:
    authorization = request.headers.get("Authorization", "")
    if not authorization:
        raise HTTPException(status_code=401, detail="Missing authorization header")

    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(status_code=401, detail="Invalid authorization scheme")
    return token