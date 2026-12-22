"""DNS service for AnubisShield VPN.

Provides:
- Per-region DNS server management (DoH, DoT, UDP, TCP)
- Per-user custom DNS configuration
- DNS leak test endpoint
- Split-horizon DNS for enterprise
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Any, Optional

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from shared.config_service import get_config_service
from shared.database import get_session_factory as get_db_session_factory
from shared.models import DNSServer, UserDNSPreference

logger = logging.getLogger("anubis.dns")


@dataclass
class DNSServerInfo:
    """DNS server information for client configuration."""
    id: str
    hostname: str
    ip_address: str
    protocol: str
    port: int
    is_default: bool
    priority: int
    supports_ipv6: bool
    supports_dnssec: bool


@dataclass
class UserDNSConfig:
    """Complete DNS configuration for a user."""
    servers: list[DNSServerInfo]
    custom_doh_url: Optional[str]
    custom_dot_host: Optional[str]
    custom_udp_ips: list[str]
    is_custom: bool


class DNSService:
    """DNS configuration and management service."""

    def __init__(self):
        self._db_factory = get_db_session_factory()
        self._config_service = None
        self._cache: dict[str, list[DNSServer]] = {}
        self._cache_ttl = 300  # 5 minutes
        self._last_cache_update: dict[str, float] = {}

    async def initialize(self, config_service=None) -> None:
        self._config_service = config_service or await get_config_service()
        await self._warm_cache()
        logger.info("DNSService initialized")

    async def _warm_cache(self) -> None:
        """Pre-load DNS servers for all regions."""
        regions = ["default", "de", "fr", "us", "gb", "ca", "jp", "nl", "sg", "au"]
        for region in regions:
            await self.get_servers(region)

    async def _get_servers_from_db(self, region: Optional[str]) -> list[DNSServer]:
        """Fetch DNS servers from database."""
        async with get_db_session_factory() as db:
            query = select(DNSServer).where(DNSServer.is_active == True)
            if region and region != "default":
                query = query.where(
                    (DNSServer.region == region) | (DNSServer.region == None)
                ).order_by(DNSServer.priority)
            else:
                query = query.where(DNSServer.region == None).order_by(DNSServer.priority)

            result = await db.execute(query)
            return list(result.scalars().all())

    async def get_servers(self, region: Optional[str] = None) -> list[DNSServerInfo]:
        """Get DNS servers for a region (with caching)."""
        cache_key = region or "default"
        now = time.time()

        # Check cache
        if cache_key in self._cache:
            last_update = self._last_cache_update.get(cache_key, 0)
            if now - last_update < self._cache_ttl:
                return self._cache[cache_key]

        # Fetch from DB
        servers = await self._get_servers_from_db(region)
        result = [
            DNSServerInfo(
                id=s.id,
                hostname=s.hostname,
                ip_address=s.ip_address,
                protocol=s.protocol,
                port=s.port,
                is_default=s.is_default,
                priority=s.priority,
                supports_ipv6=s.supports_ipv6,
                supports_dnssec=s.supports_dnssec,
            )
            for s in servers
        ]

        # Fallback to config if no DB servers
        if not result:
            config = await get_config_service()
            return config.get_dns_config()

        self._cache[cache_key] = result
        self._last_cache_update[cache_key] = now
        return result

    async def get_user_config(self, user_id: str) -> UserDNSConfig:
        """Get complete DNS configuration for a user."""
        # Get user preference
        async with get_db_session_factory() as db:
            result = await db.execute(
                select(UserDNSPreference).where(UserDNSPreference.user_id == user_id)
            )
            pref = result.scalar_one_or_none()

        # Get default servers
        servers = await self.get_servers()

        if pref and pref.is_custom:
            custom_servers = []
            if pref.custom_doh_url:
                custom_servers.append(DNSServerInfo(
                    id="custom-doh",
                    hostname="custom-doh",
                    ip_address=pref.custom_doh_url,
                    protocol="doh",
                    port=443,
                    is_default=False,
                    priority=10,
                    supports_ipv6=True,
                    supports_dnssec=True,
                ))
            if pref.custom_dot_host:
                custom_servers.append(DNSServerInfo(
                    id="custom-dot",
                    hostname=pref.custom_dot_host,
                    ip_address=pref.custom_dot_host,
                    protocol="dot",
                    port=853,
                    is_default=False,
                    priority=20,
                    supports_ipv6=True,
                    supports_dnssec=True,
                ))
            if pref.custom_udp_ips:
                for ip in pref.custom_udp_ips:
                    custom_servers.append(DNSServerInfo(
                        id=f"custom-udp-{ip}",
                        hostname=f"custom-udp-{ip}",
                        ip_address=ip,
                        protocol="udp",
                        port=53,
                        is_default=False,
                        priority=30,
                        supports_ipv6=":" in ip,
                        supports_dnssec=False,
                    ))
            servers = custom_servers + servers

        return UserDNSConfig(
            servers=servers,
            custom_doh_url=pref.custom_doh_url if pref else None,
            custom_dot_host=pref.custom_dot_host if pref else None,
            custom_udp_ips=pref.custom_udp_ips if pref else [],
            is_custom=pref.is_custom if pref else False,
        )

    async def set_user_preference(
        self,
        user_id: str,
        dns_server_id: Optional[str] = None,
        custom_doh_url: Optional[str] = None,
        custom_dot_host: Optional[str] = None,
        custom_udp_ips: Optional[list[str]] = None,
        is_custom: bool = False,
    ) -> UserDNSPreference:
        """Set user's DNS preference."""
        async with get_db_session_factory() as db:
            result = await db.execute(
                select(UserDNSPreference).where(UserDNSPreference.user_id == user_id)
            )
            pref = result.scalar_one_or_none()

            if pref is None:
                from shared.models import UserDNSPreference
                pref = UserDNSPreference(user_id=user_id)
                db.add(pref)

            pref.dns_server_id = dns_server_id
            pref.custom_doh_url = custom_doh_url
            pref.custom_dot_host = custom_dot_host
            pref.custom_udp_ips = custom_udp_ips
            pref.is_custom = is_custom

            await db.commit()
            await db.refresh(pref)
            return pref

    async def get_dns_config_for_wireguard(self, user_id: Optional[str] = None, region: Optional[str] = None) -> dict[str, Any]:
        """Get DNS configuration formatted for WireGuard client."""
        if user_id:
            config = await self.get_user_config(user_id)
        else:
            servers = await self.get_servers(region)
            config = UserDNSConfig(
                servers=servers,
                custom_doh_url=None,
                custom_dot_host=None,
                custom_udp_ips=[],
                is_custom=False,
            )

        # Format for WireGuard config
        udp_ips = []
        doh_urls = []
        dot_hosts = []

        for server in config.servers:
            if server.protocol in ("udp", "tcp"):
                udp_ips.append(server.ip_address)
            elif server.protocol == "doh":
                doh_urls.append(server.ip_address if server.ip_address.startswith("http") else f"https://{server.hostname}/dns-query")
            elif server.protocol == "dot":
                dot_hosts.append(f"{server.hostname}:{server.port}")

        # Add custom
        if config.custom_udp_ips:
            udp_ips.extend(config.custom_udp_ips)
        if config.custom_doh_url:
            doh_urls.append(config.custom_doh_url)
        if config.custom_dot_host:
            dot_hosts.append(config.custom_dot_host)

        return {
            "dns_udp": ",".join(udp_ips) if udp_ips else "1.1.1.1,8.8.8.8",
            "dns_doh": doh_urls if doh_urls else ["https://cloudflare-dns.com/dns-query"],
            "dns_dot": dot_hosts if dot_hosts else ["1.1.1.1:853"],
            "is_custom": config.is_custom,
        }

    async def run_leak_test(self, client_ip: str) -> dict[str, Any]:
        """Run DNS leak test for a client IP.

        This would typically make requests to a DNS leak test endpoint
        and return the DNS servers the client is actually using.
        """
        # This is a placeholder - actual implementation would:
        # 1. Generate unique test domain
        # 2. Ask client to resolve it
        # 2. Check which DNS servers responded
        # 3. Compare with expected servers
        return {
            "test_id": "leak-test-placeholder",
            "client_ip": client_ip,
            "expected_servers": await self.get_servers(),
            "detected_servers": [],  # Would be populated by actual test
            "leak_detected": False,
            "tested_at": time.time(),
        }


# Global instance
_dns_service: Optional[DNSService] = None


async def get_dns_service() -> DNSService:
    global _dns_service
    if _dns_service is None:
        _dns_service = DNSService()
        await _dns_service.initialize()
    return _dns_service


async def close_dns_service() -> None:
    global _dns_service
    _dns_service = None