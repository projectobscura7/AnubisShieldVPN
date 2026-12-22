"""Shared libraries for AnubisShield VPN.

Common modules:
- config: Centralized configuration with Pydantic Settings
- config_service: Runtime configuration service with hot-reload
- database: Shared database setup and session management
- models: Shared SQLAlchemy models (IPAM, DNS, Keys, Billing, Observability, etc.)
- ipam: IP Address Management service
- dns: DNS configuration and leak test service
"""

from shared.config import Settings, get_settings, get_config
from shared.config_service import ConfigService, get_config_service, close_config_service, config_service_lifespan
from shared.database import Base, get_engine, get_session_factory, get_db_session, init_db, close_db
from shared.models import (
    # IPAM
    IPPool, IPLease, IPPoolStatus, LeaseStatus,
    # DNS
    DNSServer, UserDNSPreference,
    # Keys
    WireGuardKey, KeyRotationSchedule,
    # Device Trust
    DeviceAttestation, DeviceFingerprint, AttestationStatus,
    # Billing
    Coupon, Referral, Affiliate, UsageMeter,
    # Observability
    AlertRule, SyntheticProbe, Runbook,
    # Configuration
    Configuration,
    # Enums
    Platform, DeviceStatus, AttestationStatus,
    IPPoolStatus, LeaseStatus,
)
from shared.ipam import IPAMService, get_ipam_service, close_ipam_service, ipam_service_lifespan, AllocationResult, PoolInfo
from shared.dns import DNSService, get_dns_service, close_dns_service, DNSServerInfo, UserDNSConfig

__all__ = [
    # Config
    "Settings", "get_settings", "get_config",
    "ConfigService", "get_config_service", "close_config_service", "config_service_lifespan",
    # Database
    "Base", "get_engine", "get_session_factory", "get_db_session", "init_db", "close_db",
    # Models
    "IPPool", "IPLease", "IPPoolStatus", "LeaseStatus",
    "DNSServer", "UserDNSPreference",
    "WireGuardKey", "KeyRotationSchedule",
    "DeviceAttestation", "DeviceFingerprint", "AttestationStatus",
    "Coupon", "Referral", "Affiliate", "UsageMeter",
    "AlertRule", "SyntheticProbe", "Runbook",
    "Configuration",
    "Platform", "DeviceStatus", "AttestationStatus",
    "IPPoolStatus", "LeaseStatus",
    # IPAM
    "IPAMService", "get_ipam_service", "close_ipam_service", "ipam_service_lifespan",
    "AllocationResult", "PoolInfo",
    # DNS
    "DNSService", "get_dns_service", "close_dns_service",
    "DNSServerInfo", "UserDNSConfig",
]