from datetime import datetime
from pydantic import BaseModel, Field


class AssignmentRequest(BaseModel):
    device_id: str = Field(min_length=3, max_length=128)
    preferred_region: str | None = Field(default=None, max_length=8)


class AssignmentResponse(BaseModel):
    assignment_id: str
    region: str
    node_id: str
    endpoint: str
    server_public_key: str


class HealthCheckRequest(BaseModel):
    node_id: str = Field(min_length=3, max_length=128)
    latency_ms: int = Field(ge=0, le=10000)
    packet_loss_percent: int = Field(ge=0, le=100)
    load_percent: int = Field(ge=0, le=100)


class HealthCheckResponse(BaseModel):
    node_id: str
    status: str
    message: str


class NodeSummary(BaseModel):
    id: str
    name: str
    region: str
    status: str
    endpoint: str
    max_sessions: int
    active_sessions: int


class NodeQualityScoreResponse(BaseModel):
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
