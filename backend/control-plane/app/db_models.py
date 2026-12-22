from __future__ import annotations

import enum
import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, Index, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class NodeStatus(str, enum.Enum):
    healthy = "healthy"
    degraded = "degraded"
    maintenance = "maintenance"
    offline = "offline"


class AssignmentStatus(str, enum.Enum):
    issued = "issued"
    active = "active"
    ended = "ended"


class Node(Base):
    __tablename__ = "nodes"
    __table_args__ = (
        UniqueConstraint("name", name="uq_nodes_name"),
        Index("ix_nodes_region_status", "region", "status"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name: Mapped[str] = mapped_column(String(64), index=True)
    region: Mapped[str] = mapped_column(String(8), index=True)
    endpoint: Mapped[str] = mapped_column(String(128))
    public_key: Mapped[str] = mapped_column(String(255))
    max_sessions: Mapped[int] = mapped_column(Integer, default=1000)
    active_sessions: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[NodeStatus] = mapped_column(
        Enum(NodeStatus, native_enum=False),
        default=NodeStatus.healthy,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )

    health_samples: Mapped[list[NodeHealthSample]] = relationship(back_populates="node")
    assignments: Mapped[list[NodeAssignment]] = relationship(back_populates="node")


class NodeHealthSample(Base):
    __tablename__ = "node_health_samples"
    __table_args__ = (
        Index("ix_health_node_created", "node_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    node_id: Mapped[str] = mapped_column(ForeignKey("nodes.id", ondelete="CASCADE"), index=True)
    latency_ms: Mapped[int] = mapped_column(Integer)
    packet_loss_percent: Mapped[int] = mapped_column(Integer)
    load_percent: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    node: Mapped[Node] = relationship(back_populates="health_samples")


class NodeAssignment(Base):
    __tablename__ = "node_assignments"
    __table_args__ = (
        Index("ix_assignments_device_status", "external_device_id", "status"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    external_device_id: Mapped[str] = mapped_column(String(128), index=True)
    node_id: Mapped[str] = mapped_column(ForeignKey("nodes.id", ondelete="CASCADE"), index=True)
    assigned_region: Mapped[str] = mapped_column(String(8), index=True)
    status: Mapped[AssignmentStatus] = mapped_column(
        Enum(AssignmentStatus, native_enum=False),
        default=AssignmentStatus.issued,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    node: Mapped[Node] = relationship(back_populates="assignments")
