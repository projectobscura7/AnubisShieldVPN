"""IP Address Management (IPAM) for AnubisShield VPN.

Provides:
- Per-node CIDR pool management
- Lease-based IP allocation with TTL and renewal
- IPv4 and IPv6 support
- Conflict detection and resolution
- Lease cleanup and expiration handling
"""

from __future__ import annotations

import ipaddress
import logging
import random
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import and_, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from shared.config_service import get_config_service
from shared.database import get_session_factory as get_db_session_factory
from shared.models import IPPool, IPLease

logger = logging.getLogger("anubis.ipam")


@dataclass
class AllocationResult:
    """Result of an IP allocation attempt."""
    success: bool
    ip_address: Optional[str] = None
    lease_id: Optional[str] = None
    pool_id: Optional[str] = None
    error: Optional[str] = None
    gateway: Optional[str] = None
    dns_servers: Optional[list[str]] = None
    cidr: Optional[str] = None
    expires_at: Optional[float] = None


@dataclass
class PoolInfo:
    """Information about an IP pool."""
    id: str
    node_id: Optional[str]
    cidr: str
    version: int  # 4 or 6
    gateway: Optional[str]
    dns_servers: list[str]
    total_ips: int
    used_ips: int
    available_ips: int
    utilization_percent: float


class IPAMService:
    """IP Address Management service.

    Handles allocation, renewal, and release of IP addresses from pools.
    """

    def __init__(self):
        self._db_factory = get_db_session_factory()
        self._config_service = None
        self._initialized = False

    async def initialize(self, config_service=None) -> None:
        """Initialize the IPAM service."""
        self._config_service = config_service or await get_config_service()
        self._initialized = True
        logger.info("IPAMService initialized")

    # ---- Pool Management ----

    async def create_pool(
        self,
        cidr: str,
        node_id: Optional[str] = None,
        gateway: Optional[str] = None,
        dns_servers: Optional[list[str]] = None,
        version: Optional[int] = None,
    ) -> IPPool:
        """Create a new IP pool."""
        if version is None:
            network = ipaddress.ip_network(cidr, strict=False)
            version = network.version

        if gateway is None:
            network = ipaddress.ip_network(cidr, strict=False)
            gateway = str(network.network_address + 1)

        if dns_servers is None:
            config = await get_config_service()
            dns_str = config.get_string("wg_client_dns_servers", "1.1.1.1,8.8.8.8")
            dns_servers = [s.strip() for s in dns_str.split(",") if s.strip()]

        async with get_db_session_factory() as db:
            pool = IPPool(
                node_id=node_id,
                cidr=cidr,
                version=version,
                gateway=gateway,
                dns_servers=dns_servers,
            )
            db.add(pool)
            await db.commit()
            await db.refresh(pool)
            logger.info("Created IP pool %s (%s) for node %s", pool.id, cidr, node_id)
            return pool

    async def get_pool(self, pool_id: str) -> Optional[IPPool]:
        """Get a pool by ID."""
        async with get_db_session_factory() as db:
            result = await db.execute(select(IPPool).where(IPPool.id == pool_id))
            return result.scalar_one_or_none()

    async def get_pools_for_node(self, node_id: str) -> list[IPPool]:
        """Get all pools for a node."""
        async with get_db_session_factory() as db:
            result = await db.execute(
                select(IPPool).where(IPPool.node_id == node_id).order_by(IPPool.version)
            )
            return list(result.scalars().all())

    async def get_or_create_node_pool(self, node_id: str, region: str) -> IPPool:
        """Get existing pool for node or create one."""
        pools = await self.get_pools_for_node(node_id)
        if pools:
            return pools[0]

        # Generate CIDR for node based on region
        config = await get_config_service()
        cidr_template = config.get_string("wg_server_cidr_per_node", "10.{node_id}.0.0/24")

        # For now, use a simple hash of node_id to generate consistent CIDR
        node_hash = hash(node_id) % 254 + 1
        region_offset = hash(region) % 254
        cidr = f"10.{region_offset}.{node_hash}.0/24"

        return await self.create_pool(
            cidr=cidr,
            node_id=node_id,
            gateway=f"10.{region_offset}.{node_hash}.1",
        )

    async def get_pool_info(self, pool_id: str) -> Optional[PoolInfo]:
        """Get detailed pool information."""
        pool = await self.get_pool(pool_id)
        if not pool:
            return None

        async with get_db_session_factory() as db:
            used_count = await db.execute(
                select(func.count(IPLease.id)).where(
                    and_(IPLease.pool_id == pool_id, IPLease.expires_at > time.time())
                )
            )
            used = used_count.scalar() or 0

        network = ipaddress.ip_network(pool.cidr, strict=False)
        total = network.num_addresses - 2  # Exclude network and broadcast
        if network.version == 6:
            total = network.num_addresses  # IPv6 doesn't reserve broadcast

        return PoolInfo(
            id=pool.id,
            node_id=pool.node_id,
            cidr=pool.cidr,
            version=pool.version,
            gateway=pool.gateway,
            dns_servers=pool.dns_servers or [],
            total_ips=total,
            used_ips=used,
            available_ips=max(0, total - used),
            utilization_percent=(used / total * 100) if total > 0 else 0,
        )

    # ---- Allocation ----

    async def allocate(
        self,
        client_id: str,
        pool_id: Optional[str] = None,
        node_id: Optional[str] = None,
        region: Optional[str] = None,
        preferred_ip: Optional[str] = None,
        ttl_seconds: Optional[int] = None,
    ) -> AllocationResult:
        """Allocate an IP address for a client.

        Args:
            client_id: Unique client identifier (device external ID)
            pool_id: Specific pool to allocate from
            node_id: Node ID (used to find pool if pool_id not given)
            region: Region code (used to find/create pool)
            preferred_ip: Preferred IP address (if available)
            ttl_seconds: Lease TTL override

        Returns:
            AllocationResult with allocated IP or error
        """
        if not self._initialized:
            await self.initialize()

        config = await get_config_service()
        ttl = ttl_seconds or config.get_int("ipam_lease_ttl_seconds", 3600)

        # Determine pool
        pool = None
        if pool_id:
            pool = await self.get_pool(pool_id)
        elif node_id:
            pool = await self.get_or_create_node_pool(node_id, region or "unknown")
        elif region:
            # Find any pool in region
            pass  # TODO: Implement region-based pool lookup

        if not pool:
            return AllocationResult(
                success=False,
                error="No suitable IP pool found",
            )

        # Check if client already has active lease in this pool
        existing = await self._get_active_lease(client_id, pool.id)
        if existing:
            # Renew existing lease
            return await self.renew(existing.id)

        # Try preferred IP first
        if preferred_ip:
            result = await self._try_allocate_specific(pool, client_id, preferred_ip, ttl)
            if result.success:
                return result

        # Allocate random available IP
        return await self._allocate_random(pool, client_id, ttl)

    async def _try_allocate_specific(
        self,
        pool: IPPool,
        client_id: str,
        ip_str: str,
        ttl_seconds: int,
    ) -> AllocationResult:
        """Try to allocate a specific IP address."""
        try:
            ip = ipaddress.ip_address(ip_str)
            network = ipaddress.ip_network(pool.cidr, strict=False)

            if ip not in network:
                return AllocationResult(success=False, error="IP not in pool CIDR")

            if ip == network.network_address or (network.version == 4 and ip == network.broadcast_address):
                return AllocationResult(success=False, error="IP is network/broadcast address")

            async with get_db_session_factory() as db:
                # Check if IP is already leased
                existing = await db.execute(
                    select(IPLease).where(
                        and_(
                            IPLease.pool_id == pool.id,
                            IPLease.ip_address == str(ip),
                            IPLease.expires_at > time.time(),
                        )
                    )
                )
                if existing.scalar_one_or_none():
                    return AllocationResult(success=False, error="IP already allocated")

                # Create lease
                lease = IPLease(
                    pool_id=pool.id,
                    client_id=client_id,
                    ip_address=str(ip),
                    expires_at=time.time() + ttl_seconds,
                )
                db.add(lease)
                await db.commit()
                await db.refresh(lease)

                return AllocationResult(
                    success=True,
                    ip_address=str(ip),
                    lease_id=lease.id,
                    pool_id=pool.id,
                    gateway=pool.gateway,
                    dns_servers=pool.dns_servers,
                    cidr=pool.cidr,
                    expires_at=lease.expires_at,
                )
        except ValueError:
            return AllocationResult(success=False, error="Invalid IP address format")
        except Exception as e:
            logger.error("Specific allocation failed: %s", e)
            return AllocationResult(success=False, error=str(e))

    async def _allocate_random(
        self,
        pool: IPPool,
        client_id: str,
        ttl_seconds: int,
    ) -> AllocationResult:
        """Allocate a random available IP from the pool."""
        network = ipaddress.ip_network(pool.cidr, strict=False)

        # Get all currently leased IPs
        async with get_db_session_factory() as db:
            leased_result = await db.execute(
                select(IPLease.ip_address).where(
                    and_(
                        IPLease.pool_id == pool.id,
                        IPLease.expires_at > time.time(),
                    )
                )
            )
            leased_ips = {ipaddress.ip_address(row[0]) for row in leased_result.fetchall()}

        # Find available IPs
        available = []
        for ip in network.hosts():
            if network.version == 4:
                if ip == network.network_address or ip == network.broadcast_address:
                    continue
            if ip not in leased_ips:
                available.append(ip)

        if not available:
            return AllocationResult(
                success=False,
                error="Pool exhausted - no available IPs",
            )

        # Random selection for better distribution
        chosen_ip = random.choice(available)

        async with get_db_session_factory() as db:
            lease = IPLease(
                pool_id=pool.id,
                client_id=client_id,
                ip_address=str(chosen_ip),
                expires_at=time.time() + ttl_seconds,
            )
            db.add(lease)
            await db.commit()
            await db.refresh(lease)

            return AllocationResult(
                success=True,
                ip_address=str(chosen_ip),
                lease_id=lease.id,
                pool_id=pool.id,
                gateway=pool.gateway,
                dns_servers=pool.dns_servers,
                cidr=pool.cidr,
                expires_at=lease.expires_at,
            )

    # ---- Lease Management ----

    async def _get_active_lease(self, client_id: str, pool_id: str) -> Optional[IPLease]:
        """Get active lease for client in pool."""
        async with get_db_session_factory() as db:
            result = await db.execute(
                select(IPLease).where(
                    and_(
                        IPLease.client_id == client_id,
                        IPLease.pool_id == pool_id,
                        IPLease.expires_at > time.time(),
                    )
                ).order_by(IPLease.expires_at.desc())
            )
            return result.scalar_one_or_none()

    async def renew(self, lease_id: str, ttl_seconds: Optional[int] = None) -> AllocationResult:
        """Renew an existing lease."""
        config = await get_config_service()
        ttl = ttl_seconds or config.get_int("ipam_lease_ttl_seconds", 3600)

        async with get_db_session_factory() as db:
            result = await db.execute(select(IPLease).where(IPLease.id == lease_id))
            lease = result.scalar_one_or_none()

            if not lease:
                return AllocationResult(success=False, error="Lease not found")

            if lease.expires_at < time.time():
                return AllocationResult(success=False, error="Lease already expired")

            # Check renewal threshold
            config_service = await get_config_service()
            threshold = config_service.get_float("ipam_lease_renewal_threshold", 0.5)
            remaining = lease.expires_at - time.time()
            total_ttl = ttl
            if remaining / total_ttl > threshold:
                # Not yet time to renew, but we'll extend anyway
                pass

            lease.expires_at = time.time() + ttl
            await db.commit()
            await db.refresh(lease)

            pool = await self.get_pool(lease.pool_id)
            return AllocationResult(
                success=True,
                ip_address=lease.ip_address,
                lease_id=lease.id,
                pool_id=lease.pool_id,
                gateway=pool.gateway if pool else None,
                dns_servers=pool.dns_servers if pool else None,
                cidr=pool.cidr if pool else None,
                expires_at=lease.expires_at,
            )

    async def release(self, lease_id: str) -> bool:
        """Release a lease early."""
        async with get_db_session_factory() as db:
            result = await db.execute(select(IPLease).where(IPLease.id == lease_id))
            lease = result.scalar_one_or_none()
            if lease:
                await db.delete(lease)
                await db.commit()
                return True
        return False

    async def release_by_client(self, client_id: str, pool_id: Optional[str] = None) -> int:
        """Release all leases for a client."""
        async with get_db_session_factory() as db:
            query = select(IPLease).where(IPLease.client_id == client_id)
            if pool_id:
                query = query.where(IPLease.pool_id == pool_id)
            result = await db.execute(query)
            leases = result.scalars().all()
            count = 0
            for lease in leases:
                await db.delete(lease)
                count += 1
            await db.commit()
            return count

    async def get_lease(self, lease_id: str) -> Optional[IPLease]:
        """Get lease by ID."""
        async with get_db_session_factory() as db:
            result = await db.execute(select(IPLease).where(IPLease.id == lease_id))
            return result.scalar_one_or_none()

    async def get_client_leases(self, client_id: str) -> list[IPLease]:
        """Get all active leases for a client."""
        async with get_db_session_factory() as db:
            result = await db.execute(
                select(IPLease).where(
                    and_(
                        IPLease.client_id == client_id,
                        IPLease.expires_at > time.time(),
                    )
                )
            )
            return list(result.scalars().all())

    # ---- Cleanup ----

    async def cleanup_expired_leases(self) -> int:
        """Remove expired leases. Returns count of cleaned leases."""
        async with get_db_session_factory() as db:
            result = await db.execute(
                select(IPLease).where(IPLease.expires_at <= time.time())
            )
            expired = result.scalars().all()
            count = 0
            for lease in expired:
                await db.delete(lease)
                count += 1
            await db.commit()
            if count > 0:
                logger.info("Cleaned up %d expired IP leases", count)
            return count

    async def get_pool_utilization(self, pool_id: str) -> dict[str, Any]:
        """Get detailed pool utilization statistics."""
        pool = await self.get_pool(pool_id)
        if not pool:
            return {"error": "Pool not found"}

        info = await self.get_pool_info(pool_id)
        if not info:
            return {"error": "Failed to get pool info"}

        return {
            "pool_id": pool.id,
            "cidr": pool.cidr,
            "version": pool.version,
            "total_ips": info.total_ips,
            "used_ips": info.used_ips,
            "available_ips": info.available_ips,
            "utilization_percent": round(info.utilization_percent, 2),
            "gateway": pool.gateway,
            "dns_servers": pool.dns_servers,
            "node_id": pool.node_id,
        }


# Global instance
_ipam_service: Optional[IPAMService] = None


async def get_ipam_service() -> IPAMService:
    """Get or create the global IPAMService instance."""
    global _ipam_service
    if _ipam_service is None:
        _ipam_service = IPAMService()
        await _ipam_service.initialize()
    return _ipam_service


async def close_ipam_service() -> None:
    """Close the global IPAMService."""
    global _ipam_service
    _ipam_service = None


@asynccontextmanager
async def ipam_service_lifespan():
    """Lifespan context manager for FastAPI."""
    service = await get_ipam_service()
    try:
        yield service
    finally:
        await close_ipam_service()