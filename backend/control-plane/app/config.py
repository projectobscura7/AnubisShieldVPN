"""Control Plane specific configuration.

Extends the shared configuration with CP-specific settings.
"""

import os
from typing import Any

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from shared.config import Settings as SharedSettings, get_settings as get_shared_settings
from shared.config_service import ConfigService, get_config_service


class Settings(SharedSettings):
    """Control Plane specific settings extending shared configuration."""

    model_config = SettingsConfigDict(
        env_prefix="ANUBIS_CP_",
        env_file=".env",
        extra="ignore",
        env_nested_delimiter="__",
    )

    # Override CP-specific defaults
    database_url: str = "sqlite+aiosqlite:///./anubis_cp.db"
    auto_create_schema: bool = True
    api_base_url: str = "http://127.0.0.1:8000"
    api_admin_bearer_token: str = "anubis-cp-admin-dev-token"

    @model_validator(mode="after")
    def resolve_database_url(self) -> "Settings":
        postgres_password = os.environ.get("ANUBIS_POSTGRES_PASSWORD", "").strip()
        if not postgres_password:
            return self

        self.database_url = self.database_url.replace("${ANUBIS_POSTGRES_PASSWORD}", postgres_password)
        self.database_url = self.database_url.replace("CHANGE_ME_POSTGRES_PASSWORD", postgres_password)
        return self


def get_settings():
    """Get Control Plane settings instance (cached)."""
    return Settings()


settings = get_settings()


def get_config_service() -> "ConfigService":
    """Get the ConfigService instance."""
    from shared.config_service import get_config_service as _get_config_service
    return _get_config_service()