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

    readiness_timeout_seconds: float = Field(default=2.0, gt=0, le=30)
    consumer_retry_delay_seconds: float = Field(default=2.0, gt=0, le=60)


@lru_cache
def get_settings() -> Settings:
    """Cache settings so the process reads the environment once at startup."""
    return Settings()
