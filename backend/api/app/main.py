from contextlib import asynccontextmanager
import logging
import time
import uuid

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.responses import Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from sqlalchemy import text

from app.config import settings, validate_security_settings
from app.database import Base, engine
from app import db_models  # noqa: F401
from app.security_controls import (
    InMemoryRateLimiter,
    build_security_headers_content,
    client_ip_from_request,
    resolve_rate_limit,
)
from app.routers.account import router as account_router
from app.routers.admin import router as admin_router
from app.routers.auth import router as auth_router
from app.routers.beta import router as beta_router
from app.routers.billing import router as billing_router
from app.routers.devices import router as devices_router
from app.routers.health import router as health_router
from app.routers.nodes import router as nodes_router
from app.routers.sessions import router as sessions_router
from app.routers.status import router as status_router
from app.routers.support import admin_router as support_admin_router
from app.routers.support import user_router as support_user_router
from app.routers.telemetry import router as telemetry_router
from app.telemetry import telemetry_lifespan, instrument_app

logger = logging.getLogger("anubis.api")

_request_counter = Counter(
    "anubis_api_http_requests_total",
    "Total number of API HTTP requests",
    ["method", "status"],
)
_request_latency = Histogram(
    "anubis_api_http_request_duration_seconds",
    "API HTTP request latency in seconds",
    ["method", "status"],
)

_rate_limiter = InMemoryRateLimiter(window_seconds=settings.rate_limit_window_seconds)
_security_headers = build_security_headers_content(
    "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
)

if not logging.getLogger().handlers:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )


def _docs_are_enabled() -> bool:
    return settings.environment.strip().lower() == "development"


@asynccontextmanager
async def lifespan(app: FastAPI):
    validate_security_settings()
    async with engine.begin() as conn:
        if settings.database_url.startswith("sqlite"):
            await conn.execute(text("PRAGMA foreign_keys=ON"))
        if settings.auto_create_schema:
            await conn.run_sync(Base.metadata.create_all)
        await _ensure_legacy_sqlite_migrations(conn)

    # Setup telemetry
    async with telemetry_lifespan(app):
        yield


async def _ensure_legacy_sqlite_migrations(conn) -> None:
    if not settings.database_url.startswith("sqlite"):
        return

    migrations = (
        ("devices", "private_key", "TEXT"),
        ("tunnel_sessions", "client_private_key", "TEXT"),
    )

    for table_name, column_name, column_type in migrations:
        table_exists = await conn.execute(
            text("SELECT name FROM sqlite_master WHERE type='table' AND name=:table_name"),
            {"table_name": table_name},
        )
        if table_exists.fetchone() is None:
            continue

        columns = await conn.execute(text(f"PRAGMA table_info({table_name})"))
        column_names = {row[1] for row in columns.fetchall()}
        if column_name in column_names:
            continue

        logger.warning("Applying legacy SQLite migration: adding %s.%s column", table_name, column_name)
        await conn.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {column_type}"))


app = FastAPI(
    title="AnubisShield API",
    version="0.1.0",
    description="Public API for AnubisShield VPN mobile clients.",
    docs_url="/docs" if _docs_are_enabled() else None,
    redoc_url="/redoc" if _docs_are_enabled() else None,
    openapi_url="/openapi.json" if _docs_are_enabled() else None,
    lifespan=lifespan,
)


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    request_id = getattr(request.state, "request_id", "n/a")
    payload = {
        "error": {
            "code": "http_error",
            "message": str(exc.detail),
        },
        "request_id": request_id,
    }
    return JSONResponse(status_code=exc.status_code, content=payload, headers=exc.headers)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    request_id = getattr(request.state, "request_id", "n/a")
    payload = {
        "error": {
            "code": "validation_error",
            "message": "Request validation failed",
            "details": exc.errors(),
        },
        "request_id": request_id,
    }
    return JSONResponse(status_code=422, content=payload)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    request_id = getattr(request.state, "request_id", "n/a")
    logger.exception("unhandled_exception request_id=%s", request_id)
    payload = {
        "error": {
            "code": "internal_error",
            "message": "Internal server error",
        },
        "request_id": request_id,
    }
    return JSONResponse(status_code=500, content=payload)


@app.middleware("http")
async def request_context_middleware(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
    request.state.request_id = request_id
    start = time.perf_counter()

    limit_group, limit_value = resolve_rate_limit(
        path=request.url.path,
        auth_max=settings.rate_limit_auth_max_requests,
        session_max=settings.rate_limit_session_max_requests,
        health_max=settings.rate_limit_health_max_requests,
        default_max=settings.rate_limit_default_max_requests,
    )
    client_ip = client_ip_from_request(request)
    allowed = await _rate_limiter.allow(
        key=f"{limit_group}:{client_ip}",
        limit=limit_value,
    )
    if not allowed:
        duration_s = max(0.0, time.perf_counter() - start)
        _request_counter.labels(method=request.method, status="429").inc()
        _request_latency.labels(method=request.method, status="429").observe(duration_s)
        payload = {
            "error": {
                "code": "rate_limited",
                "message": "Too many requests",
            },
            "request_id": request_id,
        }
        return JSONResponse(
            status_code=429,
            content=payload,
            headers={
                "X-Request-ID": request_id,
                "Retry-After": str(max(1, settings.rate_limit_window_seconds)),
            },
        )

    try:
        response = await call_next(request)
    except Exception:
        duration_s = max(0.0, time.perf_counter() - start)
        _request_counter.labels(method=request.method, status="500").inc()
        _request_latency.labels(method=request.method, status="500").observe(duration_s)
        duration_ms = (time.perf_counter() - start) * 1000
        logger.exception(
            "request_failed method=%s path=%s duration_ms=%.2f request_id=%s",
            request.method,
            request.url.path,
            duration_ms,
            request_id,
        )
        raise

    duration_ms = (time.perf_counter() - start) * 1000
    logger.info(
        "request_complete method=%s path=%s status=%s duration_ms=%.2f request_id=%s",
        request.method,
        request.url.path,
        response.status_code,
        duration_ms,
        request_id,
    )
    response.headers["X-Request-ID"] = request_id
    status_str = str(response.status_code)
    _request_counter.labels(method=request.method, status=status_str).inc()
    _request_latency.labels(method=request.method, status=status_str).observe(max(0.0, (time.perf_counter() - start)))
    if settings.enable_security_headers:
        for header_name, header_value in _security_headers.items():
            response.headers[header_name] = header_value
        if request.url.scheme.lower() == "https":
            response.headers["Strict-Transport-Security"] = (
                f"max-age={settings.hsts_max_age_seconds}; includeSubDomains"
            )
    return response

app.include_router(health_router)
app.include_router(auth_router)
app.include_router(account_router)
app.include_router(devices_router)
app.include_router(nodes_router)
app.include_router(sessions_router)
app.include_router(telemetry_router)
app.include_router(billing_router)
app.include_router(admin_router)
app.include_router(beta_router)
app.include_router(status_router)
app.include_router(support_user_router)
app.include_router(support_admin_router)


@app.get("/metrics")
def metrics() -> Response:
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)
