"""Centralized configuration system for AnubisShield VPN.

Uses Pydantic Settings for validation, with layered priority:
1. Default values (code)
2. .env file
3. Environment variables
4. Database-backed runtime config (ConfigService)

All hardcoded values should migrate here.
"""

from __future__ import annotations

import os
from functools import lru_cache
from typing import Any, Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings with validation and defaults."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
        env_nested_delimiter="__",
    )

    # ============================================================
    # APPLICATION
    # ============================================================
    app_name: str = "AnubisShield VPN"
    app_version: str = "0.1.0"
    environment: Literal["development", "staging", "production"] = "development"
    debug: bool = False
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    # ============================================================
    # DATABASE
    # ============================================================
    database_url: str = Field(
        default="sqlite+aiosqlite:///./anubis.db",
        description="SQLAlchemy async database URL",
    )
    database_pool_size: int = Field(default=10, ge=1, le=100)
    database_max_overflow: int = Field(default=20, ge=0, le=100)
    database_pool_timeout: int = Field(default=30, ge=1, le=300)
    database_pool_recycle: int = Field(default=3600, ge=60, le=86400)
    database_echo: bool = Field(default=False)
    auto_create_schema: bool = Field(default=True)

    @field_validator("database_url", mode="before")
    @classmethod
    def _resolve_database_url(cls, v: str) -> str:
        """Allow ${ANUBIS_POSTGRES_PASSWORD} and CHANGE_ME_POSTGRES_PASSWORD placeholders."""
        if not isinstance(v, str):
            return v
        pg_password = os.environ.get("ANUBIS_POSTGRES_PASSWORD", "").strip()
        if pg_password:
            v = v.replace("${ANUBIS_POSTGRES_PASSWORD}", pg_password)
            v = v.replace("CHANGE_ME_POSTGRES_PASSWORD", pg_password)
        return v

    # ============================================================
    # REDIS
    # ============================================================
    redis_url: str = Field(default="redis://127.0.0.1:6379/0")
    redis_max_connections: int = Field(default=50, ge=1, le=500)
    redis_socket_timeout: int = Field(default=5, ge=1, le=60)
    redis_socket_connect_timeout: int = Field(default=5, ge=1, le=60)

    # ============================================================
    # SECURITY / AUTH
    # ============================================================
    jwt_secret_key: str = Field(
        default="anubis-dev-secret-change-in-prod",
        min_length=24,
        description="JWT signing key (min 24 chars for production)",
    )
    jwt_previous_secret_keys: str = Field(
        default="",
        description="Comma-separated previous keys for rotation grace period",
    )
    jwt_algorithm: Literal["HS256", "RS256", "ES256"] = "HS256"
    jwt_access_token_expire_minutes: int = Field(default=60, ge=5, le=1440)
    jwt_refresh_token_expire_days: int = Field(default=30, ge=1, le=365)
    jwt_issuer: str = "anubis-shield"
    jwt_audience: str = "anubis-shield-clients"

    # Rate limiting
    rate_limit_window_seconds: int = Field(default=60, ge=10, le=3600)
    rate_limit_auth_max_requests: int = Field(default=12, ge=1, le=1000)
    rate_limit_session_max_requests: int = Field(default=30, ge=1, le=1000)
    rate_limit_default_max_requests: int = Field(default=120, ge=1, le=10000)
    rate_limit_health_max_requests: int = Field(default=2000, ge=100, le=100000)

    # Auth failure lockout
    auth_fail_window_seconds: int = Field(default=300, ge=60, le=3600)
    auth_fail_max_attempts: int = Field(default=5, ge=3, le=20)
    auth_lockout_seconds: int = Field(default=300, ge=60, le=3600)

    # Security headers
    enable_security_headers: bool = True
    hsts_max_age_seconds: int = Field(default=31536000, ge=0, le=63072000)  # 1 year max
    content_security_policy: str = Field(
        default="default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
    )

    # ============================================================
    # CONTROL PLANE
    # ============================================================
    control_plane_url: str = Field(default="http://127.0.0.1:8010")
    control_plane_timeout: float = Field(default=5.0, ge=0.5, le=30.0)
    control_plane_max_retries: int = Field(default=3, ge=0, le=10)
    control_plane_retry_backoff: float = Field(default=0.5, ge=0.1, le=10.0)

    # ============================================================
    # WIREGUARD
    # ============================================================
    wg_default_port: int = Field(default=51820, ge=1, le=65535)
    wg_default_mtu: int = Field(default=1420, ge=576, le=9000)
    wg_keepalive_interval: int = Field(default=25, ge=0, le=300)  # 0 = disabled
    wg_key_rotation_days: int = Field(default=90, ge=7, le=365)
    wg_psk_enabled: bool = Field(default=False)  # Optional PSK for post-quantum
    wg_default_client_cidr: str = Field(default="10.0.0.0/16")
    wg_server_cidr_per_node: str = Field(default="10.{node_id}.0.0/24")
    wg_max_concurrent_handshakes: int = Field(default=100, ge=10, le=10000)

    # Client address allocation
    wg_client_address_pool: str = Field(default="10.0.0.0/16")
    wg_client_dns_servers: str = Field(default="1.1.1.1,8.8.8.8,1.0.0.1,9.9.9.9")

    # ============================================================
    # IPAM (IP Address Management)
    # ============================================================
    ipam_enabled: bool = Field(default=True)
    ipam_default_cidr_v4: str = Field(default="10.0.0.0/12")  # Large pool for all nodes
    ipam_default_cidr_v6: str = Field(default="fd00::/48")  # ULA prefix
    ipam_lease_ttl_seconds: int = Field(default=3600, ge=300, le=86400)  # 1h default
    ipam_lease_renewal_threshold: float = Field(default=0.5, ge=0.1, le=0.9)  # Renew at 50%
    ipam_conflict_detection: bool = Field(default=True)
    ipam_auto_expand: bool = Field(default=True)

    # ============================================================
    # DNS
    # ============================================================
    dns_default_servers: str = Field(default="1.1.1.1,8.8.8.8,1.0.0.1,9.9.9.9")
    dns_doH_endpoints: str = Field(
        default="https://cloudflare-dns.com/dns-query,https://dns.google/dns-query"
    )
    dns_doT_endpoints: str = Field(default="1.1.1.1:853,8.8.8.8:853")
    dns_allow_custom: bool = Field(default=True)
    dns_split_horizon: bool = Field(default=False)  # For enterprise

    # ============================================================
    # NODE ASSIGNMENT & HEALTH
    # ============================================================
    assignment_default_region: str = Field(default="de")
    assignment_fallback_any_region: bool = Field(default=True)
    health_check_interval_seconds: int = Field(default=30, ge=10, le=300)
    health_check_timeout_seconds: float = Field(default=3.0, ge=0.5, le=30.0)
    health_samples_window_minutes: int = Field(default=5, ge=1, le=60)
    health_max_samples_per_node: int = Field(default=20, ge=5, le=100)

    # Quality scoring weights (configurable per region via ConfigService)
    quality_weight_latency: float = Field(default=1.0, ge=0.01, le=100.0)
    quality_weight_packet_loss: float = Field(default=5.0, ge=0.01, le=100.0)
    quality_weight_load: float = Field(default=2.0, ge=0.01, le=100.0)

    # Smart rebind thresholds (per plan via ConfigService)
    rebind_threshold_free_latency_ms: int = Field(default=500, ge=50, le=5000)
    rebind_threshold_free_loss_percent: int = Field(default=20, ge=1, le=100)
    rebind_threshold_pro_latency_ms: int = Field(default=200, ge=50, le=5000)
    rebind_threshold_pro_loss_percent: int = Field(default=10, ge=1, le=100)
    rebind_threshold_family_latency_ms: int = Field(default=150, ge=50, le=5000)
    rebind_threshold_family_loss_percent: int = Field(default=5, ge=1, le=100)

    # ============================================================
    # SESSION MANAGEMENT
    # ============================================================
    session_ttl_hours_free: int = Field(default=4, ge=1, le=168)
    session_ttl_hours_pro: int = Field(default=24, ge=1, le=168)
    session_ttl_hours_family: int = Field(default=72, ge=1, le=168)
    session_ttl_hours_enterprise: int = Field(default=168, ge=1, le=168)
    session_max_concurrent_free: int = Field(default=1, ge=1, le=10)
    session_max_concurrent_pro: int = Field(default=5, ge=1, le=20)
    session_max_concurrent_family: int = Field(default=10, ge=1, le=50)
    session_max_concurrent_enterprise: int = Field(default=50, ge=1, le=200)
    session_cleanup_interval_minutes: int = Field(default=15, ge=5, le=1440)

    # ============================================================
    # BILLING / STRIPE
    # ============================================================
    stripe_secret_key: str = Field(default="")
    stripe_publishable_key: str = Field(default="")
    stripe_webhook_secret: str = Field(default="")
    stripe_api_version: str = Field(default="2024-06-20")
    stripe_trial_days: int = Field(default=7, ge=0, le=90)
    stripe_currency: str = Field(default="usd")
    stripe_tax_behavior: Literal["exclusive", "inclusive", "unspecified"] = "exclusive"

    # Plan defaults (overridable via DB)
    plan_free_max_devices: int = Field(default=1, ge=1, le=10)
    plan_free_monthly_price_cents: int = Field(default=0, ge=0)
    plan_pro_max_devices: int = Field(default=5, ge=1, le=20)
    plan_pro_monthly_price_cents: int = Field(default=999, ge=0)
    plan_family_max_devices: int = Field(default=10, ge=1, le=50)
    plan_family_monthly_price_cents: int = Field(default=1999, ge=0)
    plan_enterprise_max_devices: int = Field(default=100, ge=1, le=1000)
    plan_enterprise_monthly_price_cents: int = Field(default=0, ge=0)  # Custom

    # ============================================================
    # DEVICE TRUST & ATTESTATION
    # ============================================================
    device_attestation_required: bool = Field(default=False)  # Enable for production
    device_attestation_ios_team_id: str = Field(default="")
    device_attestation_android_package: str = Field(default="com.anubisshield.vpn")
    device_fingerprint_enabled: bool = Field(default=True)
    device_trust_score_threshold: float = Field(default=0.7, ge=0.0, le=1.0)
    device_jailbreak_detection: bool = Field(default=True)
    device_root_detection: bool = Field(default=True)

    # ============================================================
    # RATE LIMITING (Advanced)
    # ============================================================
    rate_limit_strategy: Literal["fixed_window", "sliding_window", "token_bucket"] = "sliding_window"
    rate_limit_storage: Literal["memory", "redis"] = "redis"

    # ============================================================
    # OBSERVABILITY
    # ============================================================
    otel_enabled: bool = Field(default=True)
    otel_service_name: str = Field(default="anubis-api")
    otel_exporter_endpoint: str = Field(default="http://127.0.0.1:4317")
    otel_exporter_insecure: bool = Field(default=True)
    otel_sample_rate: float = Field(default=1.0, ge=0.0, le=1.0)
    otel_propagators: str = Field(default="tracecontext,baggage")

    metrics_enabled: bool = Field(default=True)
    metrics_port: int = Field(default=9090, ge=1024, le=65535)
    metrics_path: str = Field(default="/metrics")

    tracing_enabled: bool = Field(default=True)
    tracing_sample_rate: float = Field(default=0.1, ge=0.0, le=1.0)

    logging_format: Literal["json", "console"] = "json"
    logging_output: Literal["stdout", "file"] = "stdout"
    logging_file_path: str = Field(default="/var/log/anubis/api.log")

    # ============================================================
    # FEATURE FLAGS
    # ============================================================
    feature_split_tunnel: bool = Field(default=True)
    feature_multi_hop: bool = Field(default=False)
    feature_obfuscation: bool = Field(default=False)
    feature_ipv6: bool = Field(default=True)
    feature_dns_over_https: bool = Field(default=True)
    feature_dns_over_tls: bool = Field(default=True)
    feature_kill_switch: bool = Field(default=True)
    feature_kill_switch_per_app: bool = Field(default=False)
    feature_referral: bool = Field(default=True)
    feature_affiliate: bool = Field(default=False)
    feature_marketplace: bool = Field(default=False)

    # ============================================================
    # REGION DEFAULTS
    # ============================================================
    default_regions: str = Field(
        default="de,fr,us,gb,ca,jp,nl,sg,au",
        description="Comma-separated list of default region codes",
    )

    @property
    def default_regions_list(self) -> list[str]:
        return [r.strip() for r in self.default_regions.split(",") if r.strip()]

    # ============================================================
    # JWT KEY CHAIN HELPER
    # ============================================================
    def jwt_secret_key_chain(self) -> list[str]:
        """Get ordered list of JWT keys (current + previous for rotation)."""
        keys: list[str] = []
        primary = self.jwt_secret_key.strip()
        if primary:
            keys.append(primary)
        if self.jwt_previous_secret_keys.strip():
            for key in self.jwt_previous_secret_keys.split(","):
                normalized = key.strip()
                if normalized and normalized not in keys:
                    keys.append(normalized)
        return keys

    def validate_security_settings(self) -> None:
        """Validate security settings for staging/production."""
        if self.environment not in {"staging", "production"}:
            return

        chain = self.jwt_secret_key_chain()
        if not chain:
            raise RuntimeError("JWT_SECRET_KEY must be configured for staging/production")

        for key in chain:
            if key == "anubis-dev-secret-change-in-prod":
                raise RuntimeError("Default development JWT key not allowed in staging/production")
            if len(key) < 24:
                raise RuntimeError("JWT secret keys must be at least 24 characters in staging/production")

        if not self.stripe_webhook_secret and self.environment == "production":
            raise RuntimeError("STRIPE_WEBHOOK_SECRET required in production")

    def get_plan_config(self, plan_code: str) -> dict[str, Any]:
        """Get plan configuration (falls back to defaults if not in DB)."""
        plans = {
            "free": {
                "max_devices": self.plan_free_max_devices,
                "monthly_price_cents": self.plan_free_monthly_price_cents,
                "session_ttl_hours": self.session_ttl_hours_free,
                "max_concurrent": self.session_max_concurrent_free,
            },
            "pro": {
                "max_devices": self.plan_pro_max_devices,
                "monthly_price_cents": self.plan_pro_monthly_price_cents,
                "session_ttl_hours": self.session_ttl_hours_pro,
                "max_concurrent": self.session_max_concurrent_pro,
            },
            "family": {
                "max_devices": self.plan_family_max_devices,
                "monthly_price_cents": self.plan_family_monthly_price_cents,
                "session_ttl_hours": self.session_ttl_hours_family,
                "max_concurrent": self.session_max_concurrent_family,
            },
            "enterprise": {
                "max_devices": self.plan_enterprise_max_devices,
                "monthly_price_cents": self.plan_enterprise_monthly_price_cents,
                "session_ttl_hours": self.session_ttl_hours_enterprise,
                "max_concurrent": self.session_max_concurrent_enterprise,
            },
        }
        return plans.get(plan_code, plans["free"])


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()


def get_config() -> Settings:
    """Alias for get_settings() for consistency with ConfigService."""
    return get_settings()


# For backward compatibility
settings = get_settings()