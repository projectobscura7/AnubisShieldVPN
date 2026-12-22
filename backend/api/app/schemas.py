from datetime import datetime
from pydantic import BaseModel, Field


class DeviceRegistrationRequest(BaseModel):
    device_id: str = Field(min_length=3, max_length=128)
    public_key: str = Field(min_length=16)
    platform: str = Field(pattern="^(android|ios|windows|macos)$")


class DeviceRegistrationResponse(BaseModel):
    device_id: str
    status: str


class SessionCreateRequest(BaseModel):
    device_id: str = Field(min_length=3, max_length=128)
    preferred_region: str | None = Field(default=None, max_length=8)


class SessionCreateResponse(BaseModel):
    session_id: str
    assigned_region: str
    endpoint: str
    server_public_key: str
    client_address: str
    client_private_key: str
    dns: list[str]


class SessionRebindRequest(BaseModel):
    session_id: str = Field(min_length=3, max_length=128)
    preferred_region: str | None = Field(default=None, max_length=8)


class SessionRebindResponse(BaseModel):
    session_id: str
    assigned_region: str
    endpoint: str
    server_public_key: str
    client_address: str
    client_private_key: str
    dns: list[str]
    rebind_reason: str


class AuthSignUpRequest(BaseModel):
    email: str = Field(min_length=5, max_length=320)
    password: str = Field(min_length=6, max_length=256)


class AuthSignInRequest(BaseModel):
    email: str = Field(min_length=5, max_length=320)
    password: str = Field(min_length=6, max_length=256)


class AuthTokenResponse(BaseModel):
    access_token: str
    refresh_token: str | None = None
    token_type: str = "bearer"
    expires_in_seconds: int | None = None
    user_id: str
    email: str


class AuthRefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=24)


class AuthLogoutRequest(BaseModel):
    refresh_token: str = Field(min_length=24)


class AccountMeResponse(BaseModel):
    user_id: str
    email: str
    is_active: bool


class ApiNodeSummary(BaseModel):
    id: str
    name: str
    region: str
    status: str
    endpoint: str
    max_sessions: int
    active_sessions: int


class ApiNodeListResponse(BaseModel):
    nodes: list[ApiNodeSummary]


class TelemetryMetricsRequest(BaseModel):
    """Client-side network quality metrics for smart rebind decisions."""
    session_id: str = Field(min_length=3, max_length=128)
    node_id: str = Field(min_length=3, max_length=128)
    latency_ms: int = Field(ge=0, le=10000)
    packet_loss_percent: int = Field(ge=0, le=100)
    load_percent: int = Field(ge=0, le=100)
    timestamp: datetime | None = None


class TelemetryMetricsResponse(BaseModel):
    status: str
    message: str


class NodeQualityScoreResponse(BaseModel):
    """Quality scores for available nodes."""
    node_id: str
    name: str
    region: str
    endpoint: str
    avg_latency_ms: int
    avg_packet_loss_percent: int
    avg_load_percent: int
    quality_score: float
    sample_count: int
    latest_sample_time: datetime | None = None


class SubscriptionPlanResponse(BaseModel):
    """Subscription plan definition (free, pro, family, etc.)."""
    id: str
    code: str
    display_name: str
    monthly_price_cents: int
    max_devices: int


class UserSubscriptionResponse(BaseModel):
    """Active subscription for user."""
    id: str
    plan_id: str
    plan_code: str
    plan_name: str
    status: str
    started_at: datetime
    ends_at: datetime | None = None
    max_devices: int


class BillingInvoiceResponse(BaseModel):
    """Invoice for subscription billing."""
    id: str
    stripe_invoice_id: str | None
    amount_cents: int
    currency: str
    status: str
    period_start: datetime
    period_end: datetime
    due_at: datetime | None = None
    paid_at: datetime | None = None
    created_at: datetime


class SupportTicketCreateRequest(BaseModel):
    category: str = Field(default="connectivity", min_length=3, max_length=32)
    subject: str = Field(min_length=3, max_length=160)
    message: str = Field(min_length=8, max_length=4000)
    device_id: str | None = Field(default=None, max_length=128)
    session_id: str | None = Field(default=None, max_length=64)
    request_id: str | None = Field(default=None, max_length=64)
    app_version: str | None = Field(default=None, max_length=32)


class SupportTicketCreateResponse(BaseModel):
    ticket_id: str
    status: str
    created_at: datetime


class SupportTicketSummary(BaseModel):
    id: str
    user_id: str
    email: str
    category: str
    subject: str
    message: str
    device_id: str | None = None
    session_id: str | None = None
    request_id: str | None = None
    app_version: str | None = None
    status: str
    created_at: datetime
    updated_at: datetime


class SupportTicketUpdateRequest(BaseModel):
    status: str | None = Field(default=None, pattern="^(triaged|resolved)$")
    admin_notes: str | None = Field(default=None, max_length=4000)
