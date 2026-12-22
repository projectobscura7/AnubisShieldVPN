"""Shared database models for AnubisShield VPN.

Common models used by both API and Control Plane services.
"""

from __future__ import annotations

import enum
import time
import uuid
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import DateTime, Enum, ForeignKey, Index, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.dialects.postgresql import INET, CIDR

from shared.database import Base


# ============================================================
# ENUMS
# ============================================================

class Platform(str, enum.Enum):
    android = "android"
    ios = "ios"
    windows = "windows"
    macos = "macos"
    linux = "linux"
    router = "router"


class DeviceStatus(str, enum.Enum):
    active = "active"
    inactive = "inactive"
    revoked = "revoked"
    pending = "pending"


class AttestationStatus(str, enum.Enum):
    unverified = "unverified"
    verified = "verified"
    failed = "failed"
    not_supported = "not_supported"


class IPPoolStatus(str, enum.Enum):
    active = "active"
    maintenance = "maintenance"
    depleted = "depleted"
    archived = "archived"


class LeaseStatus(str, enum.Enum):
    active = "active"
    expired = "expired"
    released = "released"
    conflicting = "conflicting"


# ============================================================
# IPAM MODELS
# ============================================================

class IPPool(Base):
    """IP address pool for a node or region."""
    __tablename__ = "ip_pools"
    __table_args__ = (
        UniqueConstraint("cidr", name="uq_ip_pools_cidr"),
        Index("ix_ip_pools_node_id", "node_id"),
        Index("ix_ip_pools_region_status", "region", "status"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    node_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True, index=True)
    region: Mapped[Optional[str]] = mapped_column(String(8), nullable=True, index=True)
    cidr: Mapped[str] = mapped_column(String(64), index=True)  # e.g., "10.0.0.0/24"
    version: Mapped[int] = mapped_column(Integer, default=4)  # 4 or 6
    gateway: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    dns_servers: Mapped[Optional[list[str]]] = mapped_column(Text, nullable=True)  # JSON array
    status: Mapped[IPPoolStatus] = mapped_column(
        Enum(IPPoolStatus, native_enum=False),
        default=IPPoolStatus.active,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )

    # Relationships
    node: Mapped[Optional["Node"]] = relationship(back_populates="ip_pools")
    leases: Mapped[list["IPLease"]] = relationship(back_populates="pool", cascade="all, delete-orphan")


class IPLease(Base):
    """IP address lease for a client device."""
    __tablename__ = "ip_leases"
    __table_args__ = (
        Index("ix_ip_leases_pool_expires", "pool_id", "expires_at"),
        Index("ix_ip_leases_client_expires", "client_id", "expires_at"),
        Index("ix_ip_leases_ip_pool", "ip_address", "pool_id", unique=True),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    pool_id: Mapped[str] = mapped_column(ForeignKey("ip_pools.id", ondelete="CASCADE"), index=True)
    client_id: Mapped[str] = mapped_column(String(128), index=True)  # Device external ID
    ip_address: Mapped[str] = mapped_column(String(64))  # IP as string
    status: Mapped[LeaseStatus] = mapped_column(
        Enum(LeaseStatus, native_enum=False),
        default=LeaseStatus.active,
        index=True,
    )
    expires_at: Mapped[float] = mapped_column(index=True)  # Unix timestamp
    renewed_at: Mapped[Optional[float]] = mapped_column(nullable=True)  # Unix timestamp
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )

    # Relationships
    pool: Mapped["IPPool"] = relationship(back_populates="leases")


# ============================================================
# DNS MODELS
# ============================================================

class DNSServer(Base):
    """DNS server configuration."""
    __tablename__ = "dns_servers"
    __table_args__ = (
        Index("ix_dns_servers_region_protocol", "region", "protocol"),
        Index("ix_dns_servers_default", "is_default"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    region: Mapped[Optional[str]] = mapped_column(String(8), nullable=True, index=True)
    hostname: Mapped[str] = mapped_column(String(255))
    ip_address: Mapped[str] = mapped_column(String(64))  # IP or hostname
    protocol: Mapped[str] = mapped_column(String(16))  # "udp", "tcp", "doh", "dot"
    port: Mapped[int] = mapped_column(Integer, default=53)
    is_default: Mapped[bool] = mapped_column(default=False)
    priority: Mapped[int] = mapped_column(Integer, default=100)  # Lower = higher priority
    is_active: Mapped[bool] = mapped_column(default=True)
    supports_ipv6: Mapped[bool] = mapped_column(default=True)
    supports_dnssec: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )


class UserDNSPreference(Base):
    """Per-user custom DNS configuration."""
    __tablename__ = "user_dns_preferences"
    __table_args__ = (
        UniqueConstraint("user_id", name="uq_user_dns_preference"),
        Index("ix_user_dns_server", "dns_server_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(String(36), index=True)
    dns_server_id: Mapped[Optional[str]] = mapped_column(ForeignKey("dns_servers.id", ondelete="SET NULL"), nullable=True)
    is_custom: Mapped[bool] = mapped_column(default=False)
    custom_doh_url: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    custom_dot_host: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    custom_udp_ips: Mapped[Optional[list[str]]] = mapped_column(Text, nullable=True)  # JSON array
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )

    # Relationships
    dns_server: Mapped[Optional["DNSServer"]] = relationship()


# ============================================================
# KEY MANAGEMENT MODELS
# ============================================================

class WireGuardKey(Base):
    """WireGuard key pair with rotation metadata."""
    __tablename__ = "wireguard_keys"
    __table_args__ = (
        Index("ix_wg_keys_node_status", "node_id", "status"),
        Index("ix_wg_keys_rotation", "next_rotation"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    node_id: Mapped[str] = mapped_column(String(36), index=True)
    private_key: Mapped[str] = mapped_column(String(255))  # Base64 encoded
    public_key: Mapped[str] = mapped_column(String(255))  # Base64 encoded
    psk: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)  # Pre-shared key
    status: Mapped[str] = mapped_column(String(32), default="active", index=True)  # active, retired, compromised
    rotated_at: Mapped[Optional[float]] = mapped_column(nullable=True)  # Unix timestamp
    expires_at: Mapped[Optional[float]] = mapped_column(nullable=True)  # Unix timestamp
    next_rotation: Mapped[Optional[float]] = mapped_column(nullable=True, index=True)  # Unix timestamp
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )


class KeyRotationSchedule(Base):
    """Scheduled key rotation for nodes."""
    __tablename__ = "key_rotation_schedules"
    __table_args__ = (
        UniqueConstraint("node_id", name="uq_key_rotation_node"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    node_id: Mapped[str] = mapped_column(String(36), index=True)
    frequency_days: Mapped[int] = mapped_column(Integer, default=90)
    next_rotation: Mapped[float] = mapped_column(index=True)  # Unix timestamp
    last_rotation: Mapped[Optional[float]] = mapped_column(nullable=True)
    auto_rotate: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )


# ============================================================
# DEVICE TRUST MODELS
# ============================================================

class DeviceAttestation(Base):
    """Device attestation verification record."""
    __tablename__ = "device_attestations"
    __table_args__ = (
        Index("ix_device_attestation_device_verdict", "device_id", "verdict"),
        Index("ix_device_attestation_verified", "verified_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    device_id: Mapped[str] = mapped_column(ForeignKey("devices.id", ondelete="CASCADE"), index=True)
    platform: Mapped[Platform] = mapped_column(Enum(Platform, native_enum=False))
    attestation_data: Mapped[str] = mapped_column(Text)  # JSON blob
    verdict: Mapped[AttestationStatus] = mapped_column(
        Enum(AttestationStatus, native_enum=False),
        default=AttestationStatus.unverified,
        index=True,
    )
    risk_score: Mapped[float] = mapped_column(default=0.0)  # 0.0 - 1.0
    verified_at: Mapped[Optional[float]] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )


class DeviceFingerprint(Base):
    """Device fingerprint for trust scoring."""
    __tablename__ = "device_fingerprints"
    __table_args__ = (
        UniqueConstraint("device_id", name="uq_device_fingerprint"),
        Index("ix_fingerprint_risk", "risk_score"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    device_id: Mapped[str] = mapped_column(ForeignKey("devices.id", ondelete="CASCADE"), index=True)
    fingerprint_hash: Mapped[str] = mapped_column(String(128), index=True)  # SHA256 of fingerprint
    risk_score: Mapped[float] = mapped_column(default=0.0)  # 0.0 - 1.0
    factors: Mapped[Optional[dict[str, Any]]] = mapped_column(Text, nullable=True)  # JSON
    last_seen: Mapped[Optional[float]] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )


# ============================================================
# BILLING ENHANCEMENT MODELS
# ============================================================

class Coupon(Base):
    """Promotional coupon codes."""
    __tablename__ = "coupons"
    __table_args__ = (
        UniqueConstraint("code", name="uq_coupons_code"),
        Index("ix_coupons_valid", "valid_from", "valid_to"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    code: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    type: Mapped[str] = mapped_column(String(32))  # "percentage", "fixed", "free_month"
    value: Mapped[int] = mapped_column(Integer)  # Percentage (0-100) or cents
    max_uses: Mapped[int] = mapped_column(Integer, default=1)
    used_count: Mapped[int] = mapped_column(Integer, default=0)
    valid_from: Mapped[Optional[float]] = mapped_column(nullable=True)
    valid_to: Mapped[Optional[float]] = mapped_column(nullable=True)
    plan_codes: Mapped[Optional[list[str]]] = mapped_column(Text, nullable=True)  # JSON array
    is_active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )


class Referral(Base):
    """Referral program tracking."""
    __tablename__ = "referrals"
    __table_args__ = (
        UniqueConstraint("code", name="uq_referrals_code"),
        Index("ix_referrals_referrer", "referrer_id"),
        Index("ix_referrals_status", "status"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    code: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    referrer_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    referred_id: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    reward_type: Mapped[str] = mapped_column(String(32))  # "free_month", "device_slot", "bandwidth", "credit"
    reward_value: Mapped[int] = mapped_column(Integer)  # Days, slots, GB, or cents
    status: Mapped[str] = mapped_column(String(32), default="pending")  # pending, completed, expired
    completed_at: Mapped[Optional[float]] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )


class Affiliate(Base):
    """Affiliate program."""
    __tablename__ = "affiliates"
    __table_args__ = (
        UniqueConstraint("user_id", name="uq_affiliates_user"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(String(36), index=True)
    tier: Mapped[str] = mapped_column(String(32), default="bronze")  # bronze, silver, gold, platinum
    commission_rate: Mapped[float] = mapped_column(default=0.1)  # 10%
    payout_method: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    balance: Mapped[float] = mapped_column(default=0.0)
    total_earned: Mapped[float] = mapped_column(default=0.0)
    total_paid: Mapped[float] = mapped_column(default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )


class UsageMeter(Base):
    """Usage metering for billing overages."""
    __tablename__ = "usage_meters"
    __table_args__ = (
        Index("ix_usage_meter_user_period", "user_id", "period_start", "period_end"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(String(36), index=True)
    period_start: Mapped[float] = mapped_column(index=True)  # Unix timestamp
    period_end: Mapped[float] = mapped_column(index=True)  # Unix timestamp
    bytes_up: Mapped[int] = mapped_column(default=0)
    bytes_down: Mapped[int] = mapped_column(default=0)
    total_bytes: Mapped[int] = mapped_column(default=0)
    sessions_count: Mapped[int] = mapped_column(default=0)
    total_session_seconds: Mapped[int] = mapped_column(default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )


# ============================================================
# OBSERVABILITY MODELS
# ============================================================

class AlertRule(Base):
    """Alert rule configuration."""
    __tablename__ = "alert_rules"
    __table_args__ = (
        Index("ix_alert_rules_enabled", "enabled"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    query: Mapped[str] = mapped_column(Text)  # PromQL or SQL query
    threshold: Mapped[float] = mapped_column()
    severity: Mapped[str] = mapped_column(String(32))  # "critical", "warning", "info"
    enabled: Mapped[bool] = mapped_column(default=True)
    runbook_url: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    labels: Mapped[Optional[dict[str, str]]] = mapped_column(Text, nullable=True)  # JSON
    annotations: Mapped[Optional[dict[str, str]]] = mapped_column(Text, nullable=True)  # JSON
    evaluation_interval_seconds: Mapped[int] = mapped_column(default=60)
    for_duration_seconds: Mapped[int] = mapped_column(default=0)  # How long condition must persist
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )


class SyntheticProbe(Base):
    """Synthetic monitoring probe configuration."""
    __tablename__ = "synthetic_probes"
    __table_args__ = (
        Index("ix_synthetic_probes_region", "region"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name: Mapped[str] = mapped_column(String(128))
    target: Mapped[str] = mapped_column(String(512))  # URL or host:port
    region: Mapped[str] = mapped_column(String(8), index=True)
    interval_seconds: Mapped[int] = mapped_column(default=60)
    timeout_seconds: Mapped[int] = mapped_column(default=10)
    expected_status: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    expected_content: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    probe_type: Mapped[str] = mapped_column(String(32), default="http")  # http, tcp, wireguard, dns
    is_active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )


class Runbook(Base):
    """Incident runbook."""
    __tablename__ = "runbooks"
    __table_args__ = (
        UniqueConstraint("alert_id", name="uq_runbooks_alert"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    alert_id: Mapped[str] = mapped_column(ForeignKey("alert_rules.id", ondelete="CASCADE"), index=True)
    steps_markdown: Mapped[str] = mapped_column(Text)
    escalation_contacts: Mapped[Optional[list[str]]] = mapped_column(Text, nullable=True)  # JSON
    last_reviewed: Mapped[Optional[float]] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )


# ============================================================
# CONFIGURATION MODEL
# ============================================================

class Configuration(Base):
    """Runtime configuration table (hot-reloadable)."""
    __tablename__ = "configuration"
    __table_args__ = (
        Index("ix_configuration_updated", "updated_at"),
    )

    key: Mapped[str] = mapped_column(String(256), primary_key=True)
    value: Mapped[str] = mapped_column(Text)  # Stringified value
    value_type: Mapped[str] = mapped_column(String(32), default="string")  # string, int, float, bool, json
    description: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[float] = mapped_column(default=time.time, onupdate=time.time)
    updated_by: Mapped[str] = mapped_column(String(128), default="system")

    # Need to import time for default
    @staticmethod
    def _now() -> float:
        import time
        return time.time()