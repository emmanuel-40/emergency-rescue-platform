"""Configuration read only from the environment, never from request input."""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings for the registry service.

    Every variable is prefixed with ``REGISTRY_``. This service has its own
    database URL and role; it never reads identity's configuration or tables.
    All credentials here are DEMO-only.
    """

    model_config = SettingsConfigDict(
        env_prefix="REGISTRY_", env_file=".env", extra="ignore"
    )

    service_name: str = "registry"
    environment: str = "local"
    log_level: str = "INFO"
    host: str = "0.0.0.0"
    port: int = Field(default=8002, ge=1, le=65535)

    database_url: str = "postgresql://registry:demo@localhost:5432/registry"
    rabbitmq_url: str = "amqp://demo:demo@localhost:5672/"

    # The same DEMO-only signing inputs as identity. This is a wire contract,
    # not a shared code dependency; RS256 can replace it later with no callers.
    jwt_secret: str = Field(
        default="demo_only_jwt_secret_change_me_12345", min_length=32
    )
    jwt_issuer: str = "identity-demo"
    jwt_audience: str = "emergency-rescue-demo"

    readiness_timeout_seconds: float = Field(default=2.0, gt=0, le=30)
    # Capped exponential backoff + jitter for transient consumer failures.
    consumer_retry_base_seconds: float = Field(default=1.0, gt=0)
    consumer_retry_max_seconds: float = Field(default=60.0, gt=0)


@lru_cache
def get_settings() -> Settings:
    """Cache settings so the process reads the environment once at startup."""
    return Settings()
