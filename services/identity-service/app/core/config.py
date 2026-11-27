"""Configuration is read only from the environment, never from request input."""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings for this service.

    Credentials are deliberately absent: this skeleton boots with no external
    dependencies. Database and broker settings are added in the infrastructure
    step, and secrets will come from the environment at that point.
    """

    model_config = SettingsConfigDict(
        env_prefix="IDENTITY_", env_file=".env", extra="ignore"
    )

    service_name: str = "identity"
    environment: str = "local"
    log_level: str = "INFO"
    host: str = "0.0.0.0"
    port: int = Field(default=8001, ge=1, le=65535)


@lru_cache
def get_settings() -> Settings:
    """Cache settings so the process reads the environment once at startup."""
    return Settings()
