"""Runtime configuration service backed by database.

Provides hot-reloadable configuration values stored in the database,
with in-memory caching and change notifications.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any, Callable, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from shared.config import Settings, get_settings
from shared.database import get_session_factory as get_db_session_factory

logger = logging.getLogger("anubis.config_service")


@dataclass
class ConfigValue:
    """A configuration value with metadata."""
    key: str
    value: Any
    value_type: str  # "string", "int", "float", "bool", "json"
    description: str = ""
    updated_at: float = 0
    updated_by: str = "system"

    def cast_value(self) -> Any:
        """Cast raw value to proper Python type."""
        if self.value_type == "int":
            return int(self.value)
        elif self.value_type == "float":
            return float(self.value)
        elif self.value_type == "bool":
            return str(self.value).lower() in ("true", "1", "yes", "on")
        elif self.value_type == "json":
            return json.loads(self.value)
        return str(self.value)


class ConfigChangeEvent:
    """Event fired when a configuration value changes."""
    def __init__(self, key: str, old_value: Any, new_value: Any, updated_by: str):
        self.key = key
        self.old_value = old_value
        self.new_value = new_value
        self.updated_by = updated_by
        self.timestamp = time.time()


class ConfigService:
    """Service for managing runtime configuration.

    Features:
    - Database-backed storage with in-memory cache
    - Hot-reload on change (polling + optional pub/sub)
    - Type-safe access with automatic casting
    - Change notifications for dependent services
    - Fallback to Settings defaults
    """

    def __init__(self, settings: Optional[Settings] = None):
        self._settings = settings or get_settings()
        self._cache: dict[str, ConfigValue] = {}
        self._listeners: dict[str, list[Callable[[ConfigChangeEvent], None]]] = {}
        self._poll_task: Optional[asyncio.Task] = None
        self._poll_interval = 30  # seconds
        self._running = False
        self._db_factory = get_db_session_factory()

    async def start(self) -> None:
        """Start the config service (load initial cache, start polling)."""
        await self._load_all()
        self._running = True
        self._poll_task = asyncio.create_task(self._poll_loop())
        logger.info("ConfigService started")

    async def stop(self) -> None:
        """Stop the config service."""
        self._running = False
        if self._poll_task:
            self._poll_task.cancel()
            try:
                await self._poll_task
            except asyncio.CancelledError:
                pass
        logger.info("ConfigService stopped")

    async def _load_all(self) -> None:
        """Load all configuration values from database."""
        try:
            async with self._db_factory() as db:
                from sqlalchemy import text
                result = await db.execute(
                    text("SELECT key, value, value_type, description, updated_at, updated_by FROM configuration")
                )
                rows = result.fetchall()
                for row in rows:
                    key, value, value_type, description, updated_at, updated_by = row
                    self._cache[key] = ConfigValue(
                        key=key,
                        value=value,
                        value_type=value_type,
                        description=description or "",
                        updated_at=updated_at or 0,
                        updated_by=updated_by or "system",
                    )
                logger.info("Loaded %d configuration values from database", len(self._cache))
        except Exception as e:
            logger.warning("Failed to load config from database (using defaults): %s", e)

    async def _poll_loop(self) -> None:
        """Background polling for configuration changes."""
        while self._running:
            try:
                await asyncio.sleep(self._poll_interval)
                await self._check_for_changes()
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.warning("Config poll error: %s", e)

    async def _check_for_changes(self) -> None:
        """Check database for configuration changes."""
        try:
            async with self._db_factory() as db:
                from sqlalchemy import text
                result = await db.execute(
                    text("SELECT key, value, value_type, description, updated_at, updated_by FROM configuration")
                )
                rows = result.fetchall()
                for row in rows:
                    key, value, value_type, description, updated_at, updated_by = row
                    updated_at = updated_at or 0
                    existing = self._cache.get(key)
                    if existing is None or existing.updated_at < updated_at:
                        old_value = existing.cast_value() if existing else None
                        new_config = ConfigValue(
                            key=key,
                            value=value,
                            value_type=value_type,
                            description=description or "",
                            updated_at=updated_at,
                            updated_by=updated_by or "system",
                        )
                        self._cache[key] = new_config
                        await self._notify_listeners(key, old_value, new_config.cast_value(), updated_by or "system")
                        logger.info("Config updated: %s = %s", key, value)
        except Exception as e:
            logger.warning("Config change check failed: %s", e)

    def _notify_listeners(self, key: str, old_value: Any, new_value: Any, updated_by: str) -> None:
        """Notify registered listeners of a configuration change."""
        event = ConfigChangeEvent(key, old_value, new_value, updated_by)
        listeners = self._listeners.get(key, []) + self._listeners.get("*", [])
        for listener in listeners:
            try:
                if asyncio.iscoroutinefunction(listener):
                    asyncio.create_task(listener(event))
                else:
                    listener(event)
            except Exception as e:
                logger.warning("Config listener error for %s: %s", key, e)

    def subscribe(self, key: str, callback: Callable[[ConfigChangeEvent], None]) -> Callable[[], None]:
        """Subscribe to configuration changes for a key.

        Use "*" to listen to all changes.
        Returns an unsubscribe function.
        """
        if key not in self._listeners:
            self._listeners[key] = []
        self._listeners[key].append(callback)

        def unsubscribe() -> None:
            if key in self._listeners and callback in self._listeners[key]:
                self._listeners[key].remove(callback)

        return unsubscribe

    # ---- Type-safe getters ----

    def get(self, key: str, default: Any = None) -> Any:
        """Get configuration value (raw)."""
        config = self._cache.get(key)
        if config:
            return config.cast_value()
        # Fallback to settings
        return getattr(self._settings, key, default)

    def get_string(self, key: str, default: str = "") -> str:
        val = self.get(key, default)
        return str(val) if val is not None else default

    def get_int(self, key: str, default: int = 0) -> int:
        val = self.get(key, default)
        try:
            return int(val)
        except (ValueError, TypeError):
            return default

    def get_float(self, key: str, default: float = 0.0) -> float:
        val = self.get(key, default)
        try:
            return float(val)
        except (ValueError, TypeError):
            return default

    def get_bool(self, key: str, default: bool = False) -> bool:
        val = self.get(key, default)
        if isinstance(val, bool):
            return val
        if isinstance(val, str):
            return val.lower() in ("true", "1", "yes", "on")
        return bool(val)

    def get_json(self, key: str, default: Any = None) -> Any:
        val = self.get(key, default)
        if isinstance(val, str):
            try:
                return json.loads(val)
            except json.JSONDecodeError:
                return default
        return val if val is not None else default

    # ---- Plan-specific config (with fallbacks) ----

    def get_plan_config(self, plan_code: str) -> dict[str, Any]:
        """Get plan configuration, merging DB overrides with defaults."""
        base = self._settings.get_plan_config(plan_code)
        # Override with any DB values
        prefix = f"plan.{plan_code}."
        for key in ["max_devices", "monthly_price_cents", "session_ttl_hours", "max_concurrent"]:
            db_key = f"{prefix}{key}"
            if db_key in self._cache:
                base[key] = self._cache[db_key].cast_value()
        return base

    def get_rebind_thresholds(self, plan_code: str) -> dict[str, int]:
        """Get smart rebind thresholds for a plan."""
        prefix = f"rebind_threshold_{plan_code}_"
        return {
            "latency_ms": self.get_int(f"{prefix}latency_ms", 500),
            "loss_percent": self.get_int(f"{prefix}loss_percent", 20),
        }

    def get_quality_weights(self, region: Optional[str] = None) -> dict[str, float]:
        """Get quality scoring weights, optionally per-region."""
        if region:
            region_key = f"quality_weights.{region}"
            if f"{region_key}.latency" in self._cache:
                return {
                    "latency": self.get_float(f"{region_key}.latency", 1.0),
                    "packet_loss": self.get_float(f"{region_key}.packet_loss", 5.0),
                    "load": self.get_float(f"{region_key}.load", 2.0),
                }
        return {
            "latency": self.get_float("quality_weight_latency", 1.0),
            "packet_loss": self.get_float("quality_weight_packet_loss", 5.0),
            "load": self.get_float("quality_weight_load", 2.0),
        }

    def get_wg_config(self) -> dict[str, Any]:
        """Get WireGuard configuration."""
        return {
            "default_port": self.get_int("wg_default_port", 51820),
            "default_mtu": self.get_int("wg_default_mtu", 1420),
            "keepalive_interval": self.get_int("wg_keepalive_interval", 25),
            "key_rotation_days": self.get_int("wg_key_rotation_days", 90),
            "psk_enabled": self.get_bool("wg_psk_enabled", False),
            "default_client_cidr": self.get_string("wg_default_client_cidr", "10.0.0.0/16"),
            "server_cidr_per_node": self.get_string("wg_server_cidr_per_node", "10.{node_id}.0.0/24"),
            "max_concurrent_handshakes": self.get_int("wg_max_concurrent_handshakes", 100),
            "client_address_pool": self.get_string("wg_client_address_pool", "10.0.0.0/16"),
            "client_dns_servers": self.get_string("wg_client_dns_servers", "1.1.1.1,8.8.8.8,1.0.0.1,9.9.9.9"),
        }

    def get_dns_config(self) -> dict[str, Any]:
        """Get DNS configuration."""
        return {
            "default_servers": self.get_string("dns_default_servers", "1.1.1.1,8.8.8.8"),
            "doH_endpoints": self.get_string("dns_doH_endpoints", "https://cloudflare-dns.com/dns-query"),
            "doT_endpoints": self.get_string("dns_doT_endpoints", "1.1.1.1:853"),
            "allow_custom": self.get_bool("dns_allow_custom", True),
            "split_horizon": self.get_bool("dns_split_horizon", False),
        }

    def get_ipam_config(self) -> dict[str, Any]:
        """Get IPAM configuration."""
        return {
            "enabled": self.get_bool("ipam_enabled", True),
            "default_cidr_v4": self.get_string("ipam_default_cidr_v4", "10.0.0.0/12"),
            "default_cidr_v6": self.get_string("ipam_default_cidr_v6", "fd00::/48"),
            "lease_ttl_seconds": self.get_int("ipam_lease_ttl_seconds", 3600),
            "lease_renewal_threshold": self.get_float("ipam_lease_renewal_threshold", 0.5),
            "conflict_detection": self.get_bool("ipam_conflict_detection", True),
            "auto_expand": self.get_bool("ipam_auto_expand", True),
        }

    def get_rebind_thresholds_for_plan(self, plan_code: str) -> dict[str, int]:
        """Get smart rebind thresholds for a specific plan."""
        return self.get_rebind_thresholds(plan_code)

    # ---- Admin operations ----

    async def set_value(
        self,
        key: str,
        value: Any,
        value_type: str = "string",
        description: str = "",
        updated_by: str = "api",
    ) -> bool:
        """Set a configuration value in the database."""
        try:
            async with self._db_factory() as db:
                from sqlalchemy import text
                # Upsert
                await db.execute(
                    text("""
                        INSERT INTO configuration (key, value, value_type, description, updated_at, updated_by)
                        VALUES (:key, :value, :value_type, :description, :updated_at, :updated_by)
                        ON CONFLICT (key) DO UPDATE SET
                            value = :value,
                            value_type = :value_type,
                            description = :description,
                            updated_at = :updated_at,
                            updated_by = :updated_by
                    """),
                    {
                        "key": key,
                        "value": str(value) if value_type != "json" else json.dumps(value),
                        "value_type": value_type,
                        "description": description,
                        "updated_at": time.time(),
                        "updated_by": updated_by,
                    },
                )
                await db.commit()
            return True
        except Exception as e:
            logger.error("Failed to set config %s: %s", key, e)
            return False

    async def delete_value(self, key: str) -> bool:
        """Delete a configuration value."""
        try:
            async with self._db_factory() as db:
                from sqlalchemy import text
                await db.execute(text("DELETE FROM configuration WHERE key = :key"), {"key": key})
                await db.commit()
            self._cache.pop(key, None)
            return True
        except Exception as e:
            logger.error("Failed to delete config %s: %s", key, e)
            return False


# Global instance
_config_service: Optional[ConfigService] = None


async def get_config_service() -> ConfigService:
    """Get or create the global ConfigService instance."""
    global _config_service
    if _config_service is None:
        _config_service = ConfigService()
        await _config_service.start()
    return _config_service


async def close_config_service() -> None:
    """Close the global ConfigService."""
    global _config_service
    if _config_service:
        await _config_service.stop()
        _config_service = None


@asynccontextmanager
async def config_service_lifespan():
    """Lifespan context manager for FastAPI."""
    service = await get_config_service()
    try:
        yield service
    finally:
        await close_config_service()