"""Configuration read only from the environment, never from request input."""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings for the incident service.

    Every variable is prefixed with ``INCIDENT_``. This service has its own
    database URL and role; it never reads identity's or registry's tables.
    All credentials here are DEMO-only.
    """

    model_config = SettingsConfigDict(
        env_prefix="INCIDENT_", env_file=".env", extra="ignore"
    )

    service_name: str = "incident"
    environment: str = "local"
    log_level: str = "INFO"
    host: str = "0.0.0.0"
    port: int = Field(default=8003, ge=1, le=65535)

    database_url: str = "postgresql://incident:demo@localhost:5432/incident"

    # Same DEMO-only signing inputs as identity, treated as a wire contract.
    # No runtime call to identity; see ADR-0015.
    jwt_secret: str = Field(
        default="demo_only_jwt_secret_change_me_12345", min_length=32
    )
    jwt_issuer: str = "identity-demo"
    jwt_audience: str = "emergency-rescue-demo"

    readiness_timeout_seconds: float = Field(default=2.0, gt=0, le=30)


@lru_cache
def get_settings() -> Settings:
    """Cache settings so the process reads the environment once at startup."""
    return Settings()
