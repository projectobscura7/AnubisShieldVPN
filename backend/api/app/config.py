"""API-specific configuration.

Extends the shared configuration with API-specific settings.
"""

import os
from typing import Any

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from shared.config import Settings as SharedSettings, get_settings as get_shared_settings
from shared.config_service import ConfigService, get_config_service

DEFAULT_DEV_JWT_SECRET = "anubis-dev-secret-change-in-prod"


class Settings(SharedSettings):
    """API-specific settings extending shared configuration."""

    model_config = SettingsConfigDict(
        env_prefix="ANUBIS_API_",
        env_file=".env",
        extra="ignore",
        env_nested_delimiter="__",
    )

    # Override API-specific defaults
    control_plane_url: str = "http://127.0.0.1:8010"

    @model_validator(mode="after")
    def resolve_database_url(self) -> "Settings":
        postgres_password = os.environ.get("ANUBIS_POSTGRES_PASSWORD", "").strip()
        if not postgres_password:
            return self

        self.database_url = self.database_url.replace("${ANUBIS_POSTGRES_PASSWORD}", postgres_password)
        self.database_url = self.database_url.replace("CHANGE_ME_POSTGRES_PASSWORD", postgres_password)
        return self


def get_settings() -> Settings:
    """Get API settings instance (cached)."""
    return Settings()


# Backward compatibility
settings = get_settings()


def jwt_secret_key_chain() -> list[str]:
    """Get ordered list of JWT keys for verification (current + previous)."""
    keys: list[str] = []

    primary = settings.jwt_secret_key.strip()
    if primary:
        keys.append(primary)

    if settings.jwt_previous_secret_keys.strip():
        for key in settings.jwt_previous_secret_keys.split(","):
            normalized = key.strip()
            if normalized and normalized not in keys:
                keys.append(normalized)

    return keys


def validate_security_settings() -> None:
    """Validate security settings for staging/production environments."""
    env = settings.environment.strip().lower()
    if env not in {"staging", "production"}:
        return

    chain = jwt_secret_key_chain()
    if not chain:
        raise RuntimeError("ANUBIS_API_JWT_SECRET_KEY must be configured for staging/production")

    for key in chain:
        if key == DEFAULT_DEV_JWT_SECRET:
            raise RuntimeError("Default development JWT key is not allowed in staging/production")
        if len(key) < 24:
            raise RuntimeError("JWT secret keys must be at least 24 characters in staging/production")

    # Additional production checks
    if settings.environment == "production":
        if not settings.stripe_webhook_secret:
            raise RuntimeError("STRIPE_WEBHOOK_SECRET required in production")
        if settings.debug:
            raise RuntimeError("DEBUG must be false in production")


def get_shared_settings():
    """Get the shared settings instance."""
    return get_shared_settings()


def get_config_service() -> "ConfigService":
    """Get the ConfigService instance."""
    from shared.config_service import get_config_service as _get_config_service
    return _get_config_service()