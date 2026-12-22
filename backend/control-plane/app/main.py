from contextlib import asynccontextmanager
import base64
import hashlib
import hmac
import logging
import secrets
import time
import uuid

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.openapi.docs import get_redoc_html, get_swagger_ui_html
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.responses import Response
import pathlib
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from sqlalchemy import text
from sqlalchemy import select

from app import db_models  # noqa: F401
from app.config import settings
from app.database import Base, SessionLocal, engine
from app.db_models import Node, NodeStatus
from app.routers.assign import router as assign_router
from app.routers.health import router as health_router
from app.routers.nodes import router as nodes_router
from app.routers.support_queue import router as support_queue_router
from app.routers.telemetry import router as telemetry_router
from app.telemetry import telemetry_lifespan

logger = logging.getLogger("anubis.control_plane")

_request_counter = Counter(
    "anubis_control_plane_http_requests_total",
    "Total number of control-plane HTTP requests",
    ["method", "status"],
)
_request_latency = Histogram(
    "anubis_control_plane_http_request_duration_seconds",
    "Control-plane HTTP request latency in seconds",
    ["method", "status"],
)
_ADMIN_CONSOLE_USERNAME = "admin"

if not logging.getLogger().handlers:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with engine.begin() as conn:
        if settings.database_url.startswith("sqlite"):
            await conn.execute(text("PRAGMA foreign_keys=ON"))
        if settings.auto_create_schema:
            await conn.run_sync(Base.metadata.create_all)

    async with SessionLocal() as session:
        existing = await session.execute(select(Node).limit(1))
        if existing.scalar_one_or_none() is None:
            session.add_all(
                [
                    Node(name="node-de-1", region="de", endpoint="127.0.0.1:51820", public_key="9hUMyiJ/ouKjwVVvo0SNrXNqzQieya97538pcnLrzVo=", status=NodeStatus.healthy, max_sessions=1000, active_sessions=0),
                    Node(name="node-fr-1", region="fr", endpoint="127.0.0.1:51820", public_key="OYlYK/3u23+x6yTGZZCKVjE01v2mKtmOy/9uRNXAZE0=", status=NodeStatus.healthy, max_sessions=1000, active_sessions=0),
                    Node(name="node-us-1", region="us", endpoint="127.0.0.1:51820", public_key="8j9zB9hgG7i8GRukTxsKALtx94Oi7Z0L+IRIldm6MAc=", status=NodeStatus.healthy, max_sessions=1000, active_sessions=0),
                    Node(name="node-gb-1", region="gb", endpoint="127.0.0.1:51820", public_key="H9sDVlrprzQWqnVKzfE7SOHYkvLFOJ5/ph9w1gmnQTA=", status=NodeStatus.healthy, max_sessions=1000, active_sessions=0),
                    Node(name="node-ca-1", region="ca", endpoint="127.0.0.1:51820", public_key="o0Ca0QBkHbMSA+79vf3RS6SkO94yVT0CXMHFxvEogBM=", status=NodeStatus.healthy, max_sessions=1000, active_sessions=0),
                    Node(name="node-jp-1", region="jp", endpoint="127.0.0.1:51820", public_key="Rn0wpDyQ7VnFdkWzk8DjD4a/e7MXA8B9ylynTTR4zBE=", status=NodeStatus.healthy, max_sessions=1000, active_sessions=0),
                    Node(name="node-nl-1", region="nl", endpoint="127.0.0.1:51820", public_key="v6B8pFft+bT5CT1WOUR1FuukD+vU7xDKwCY0r9z9kwU=", status=NodeStatus.healthy, max_sessions=1000, active_sessions=0),
                    Node(name="node-sg-1", region="sg", endpoint="127.0.0.1:51820", public_key="DnhUplL8lMeeze79i04c0/PKcutDP7vZbe3AEz0eEDE=", status=NodeStatus.healthy, max_sessions=1000, active_sessions=0),
                    Node(name="node-au-1", region="au", endpoint="127.0.0.1:51820", public_key="8qbCN5mkQQD5Gv2/FK2oxEVH8UulKT4SKXS72+XkNHc=", status=NodeStatus.healthy, max_sessions=1000, active_sessions=0),
                ]
            )
            await session.commit()

    # Setup telemetry
    async with telemetry_lifespan(app):
        yield


app = FastAPI(
    title="AnubisShield Control Plane",
    version="0.1.0",
    description="Node management and assignment for AnubisShield VPN.",
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
    lifespan=lifespan,
)


_ADMIN_SESSION_COOKIE = "anubis_cp_session"

def _sign_session(username: str) -> str:
    token = settings.api_admin_bearer_token.strip()
    payload = f"{username}:{int(time.time())}"
    sig = hmac.new(token.encode(), payload.encode(), hashlib.sha256).hexdigest()
    return base64.b64encode(f"{payload}:{sig}".encode()).decode()

def _verify_session(cookie: str) -> str | None:
    token = settings.api_admin_bearer_token.strip()
    try:
        decoded = base64.b64decode(cookie).decode()
        payload, sig = decoded.rsplit(":", 1)
        expected = hmac.new(token.encode(), payload.encode(), hashlib.sha256).hexdigest()
        if hmac.compare_digest(sig, expected):
            username, _ts = payload.split(":", 1)
            return username
    except Exception:
        pass
    return None

def _check_auth(request: Request) -> bool:
    """Check cookie or Basic Auth. Returns True if authorized."""
    token = settings.api_admin_bearer_token.strip()
    if not token:
        return False

    # Check session cookie first
    cookie = request.cookies.get(_ADMIN_SESSION_COOKIE, "")
    if cookie:
        username = _verify_session(cookie)
        if username and hmac.compare_digest(username, _ADMIN_CONSOLE_USERNAME):
            return True

    # Fall back to Basic Auth
    authorization = request.headers.get("Authorization", "")
    if authorization.startswith("Basic "):
        try:
            encoded_credentials = authorization.removeprefix("Basic ").strip()
            decoded_credentials = base64.b64decode(encoded_credentials).decode("utf-8")
            username, password = decoded_credentials.split(":", maxsplit=1)
            if hmac.compare_digest(username, _ADMIN_CONSOLE_USERNAME) and hmac.compare_digest(password, token):
                return True
        except Exception:
            pass

    return False


def _require_admin_console_access(request: Request) -> None:
    """Auth for browser routes: redirects to login page if unauthorized."""
    token = settings.api_admin_bearer_token.strip()
    if not token:
        raise HTTPException(status_code=503, detail="ANUBIS_CP_API_ADMIN_BEARER_TOKEN is not configured")

    if not _check_auth(request):
        raise HTTPException(
            status_code=302,
            detail="Redirecting to login",
            headers={"Location": "/login"},
        )

    try:
        encoded_credentials = authorization.removeprefix("Basic ").strip()
        decoded_credentials = base64.b64decode(encoded_credentials).decode("utf-8")
        username, password = decoded_credentials.split(":", maxsplit=1)
    except Exception as error:
        raise HTTPException(
            status_code=401,
            detail="Invalid admin credentials",
            headers={"WWW-Authenticate": 'Basic realm="AnubisShield Control Plane"'},
        ) from error

    if not hmac.compare_digest(username, _ADMIN_CONSOLE_USERNAME) or not hmac.compare_digest(password, token):
        raise HTTPException(
            status_code=401,
            detail="Invalid admin credentials",
            headers={"WWW-Authenticate": 'Basic realm="AnubisShield Control Plane"'},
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
    status_str = str(response.status_code)
    _request_counter.labels(method=request.method, status=status_str).inc()
    _request_latency.labels(method=request.method, status=status_str).observe(max(0.0, (time.perf_counter() - start)))
    response.headers["X-Request-ID"] = request_id
    return response


@app.get("/health/live")
def live() -> dict[str, str]:
    return {"status": "ok"}


def _require_web_auth(request: Request) -> RedirectResponse | None:
    """Check auth for browser routes. Returns redirect if unauthorized, None if ok."""
    token = settings.api_admin_bearer_token.strip()
    if not token:
        raise HTTPException(status_code=503, detail="ANUBIS_CP_API_ADMIN_BEARER_TOKEN is not configured")
    if not _check_auth(request):
        return RedirectResponse(url="/login", status_code=302)
    return None


@app.get("/openapi.json", include_in_schema=False)
def openapi_json(request: Request) -> dict[str, object]:
    _require_admin_console_access(request)
    return app.openapi()


@app.get("/docs", response_class=HTMLResponse, include_in_schema=False, response_model=None)
def docs(request: Request):
    if redirect := _require_web_auth(request):
        return redirect
    return get_swagger_ui_html(title="AnubisShield Control Plane - Docs", openapi_url="/openapi.json")


@app.get("/redoc", response_class=HTMLResponse, include_in_schema=False, response_model=None)
def redoc(request: Request):
    if redirect := _require_web_auth(request):
        return redirect
    return get_redoc_html(title="AnubisShield Control Plane - ReDoc", openapi_url="/openapi.json")


@app.get("/login", response_class=HTMLResponse, include_in_schema=False)
def login_page() -> HTMLResponse:
    """Serve the login page — no auth required."""
    html = (pathlib.Path(__file__).parent / "login.html").read_text(encoding="utf-8")
    return HTMLResponse(content=html)


@app.post("/auth/verify", include_in_schema=False)
def auth_verify(request: Request) -> JSONResponse:
    """Validate credentials via Basic Auth and set a session cookie."""
    token = settings.api_admin_bearer_token.strip()
    if not token:
        raise HTTPException(status_code=503, detail="Not configured")

    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Basic "):
        raise HTTPException(status_code=401, detail="Credentials required")

    try:
        encoded = auth_header.removeprefix("Basic ").strip()
        decoded = base64.b64decode(encoded).decode("utf-8")
        username, password = decoded.split(":", maxsplit=1)
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid credentials")

    if not hmac.compare_digest(username, _ADMIN_CONSOLE_USERNAME) or not hmac.compare_digest(password, token):
        raise HTTPException(status_code=401, detail="Invalid credentials")

    session = _sign_session(username)
    response = JSONResponse(content={"status": "ok", "username": username})
    response.set_cookie(
        key=_ADMIN_SESSION_COOKIE,
        value=session,
        httponly=True,
        samesite="strict",
        max_age=86400,  # 24 hours
        secure=False,    # localhost
    )
    return response


@app.get("/dashboard", response_class=HTMLResponse, include_in_schema=False, response_model=None)
def dashboard(request: Request):
    if redirect := _require_web_auth(request):
        return redirect
    html = (pathlib.Path(__file__).parent / "dashboard.html").read_text(encoding="utf-8")
    return HTMLResponse(content=html)


app.include_router(nodes_router)
app.include_router(assign_router)
app.include_router(health_router)
app.include_router(telemetry_router)
app.include_router(support_queue_router)


@app.get("/metrics")
def metrics() -> Response:
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)
