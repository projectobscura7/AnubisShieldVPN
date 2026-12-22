import asyncio
import logging
import time
from collections import deque

from fastapi import Request


_audit_logger = logging.getLogger("anubis.api.audit")


class InMemoryRateLimiter:
    """Simple in-process sliding window limiter for abuse protection."""

    def __init__(self, *, window_seconds: int) -> None:
        self._window_seconds = window_seconds
        self._hits_by_key: dict[str, deque[float]] = {}
        self._lock = asyncio.Lock()

    async def allow(self, *, key: str, limit: int) -> bool:
        now = time.monotonic()
        cutoff = now - self._window_seconds

        async with self._lock:
            hits = self._hits_by_key.get(key)
            if hits is None:
                hits = deque()
                self._hits_by_key[key] = hits

            while hits and hits[0] < cutoff:
                hits.popleft()

            if len(hits) >= limit:
                return False

            hits.append(now)
            return True


class AuthAttemptTracker:
    """Tracks failed sign-in attempts and enforces temporary lockouts."""

    def __init__(self) -> None:
        self._failures_by_key: dict[str, deque[float]] = {}
        self._locked_until_by_key: dict[str, float] = {}
        self._lock = asyncio.Lock()

    async def get_lockout_seconds(self, *, key: str) -> int:
        now = time.monotonic()
        async with self._lock:
            locked_until = self._locked_until_by_key.get(key)
            if locked_until is None:
                return 0

            if locked_until <= now:
                self._locked_until_by_key.pop(key, None)
                self._failures_by_key.pop(key, None)
                return 0

            return max(1, int(locked_until - now))

    async def register_failure(
        self,
        *,
        key: str,
        window_seconds: int,
        max_attempts: int,
        lockout_seconds: int,
    ) -> int:
        now = time.monotonic()
        cutoff = now - window_seconds

        async with self._lock:
            attempts = self._failures_by_key.get(key)
            if attempts is None:
                attempts = deque()
                self._failures_by_key[key] = attempts

            while attempts and attempts[0] < cutoff:
                attempts.popleft()

            attempts.append(now)
            if len(attempts) < max_attempts:
                return 0

            lock_until = now + lockout_seconds
            self._locked_until_by_key[key] = lock_until
            attempts.clear()
            return max(1, lockout_seconds)

    async def clear(self, *, key: str) -> None:
        async with self._lock:
            self._failures_by_key.pop(key, None)
            self._locked_until_by_key.pop(key, None)


def client_ip_from_request(request: Request) -> str:
    headers = getattr(request, "headers", {}) or {}
    forwarded_for = headers.get("X-Forwarded-For") if hasattr(headers, "get") else None
    if forwarded_for:
        first = forwarded_for.split(",", maxsplit=1)[0].strip()
        if first:
            return first

    real_ip = headers.get("X-Real-IP") if hasattr(headers, "get") else None
    if real_ip:
        return real_ip

    client = getattr(request, "client", None)
    if client and getattr(client, "host", None):
        return client.host
    return "unknown"


def resolve_rate_limit(
    *,
    path: str,
    auth_max: int,
    session_max: int,
    health_max: int,
    default_max: int,
) -> tuple[str, int]:
    if path.startswith("/health/") or path == "/metrics":
        return "health", health_max
    if path.startswith("/v1/auth/"):
        return "auth", auth_max
    if path.startswith("/v1/sessions") or path.startswith("/v1/devices/register"):
        return "session", session_max
    return "default", default_max


def build_security_headers_content(csp_value: str) -> dict[str, str]:
    return {
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "DENY",
        "Referrer-Policy": "no-referrer",
        "Permissions-Policy": "geolocation=(), microphone=(), camera=()",
        "Content-Security-Policy": csp_value,
        "Cache-Control": "no-store",
    }


def log_audit_event(
    *,
    action: str,
    result: str,
    request_id: str,
    user_id: str | None = None,
    device_id: str | None = None,
    session_id: str | None = None,
    ip: str | None = None,
    reason: str | None = None,
) -> None:
    payload = {
        "action": action,
        "result": result,
        "request_id": request_id,
    }
    if user_id:
        payload["user_id"] = user_id
    if device_id:
        payload["device_id"] = device_id
    if session_id:
        payload["session_id"] = session_id
    if ip:
        payload["ip"] = ip
    if reason:
        payload["reason"] = reason

    details = " ".join(f"{key}={value}" for key, value in payload.items())
    _audit_logger.info("audit_event %s", details)
