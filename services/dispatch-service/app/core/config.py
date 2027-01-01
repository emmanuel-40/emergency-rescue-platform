"""Configuration read only from the environment, never from request input."""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings for the dispatch projection service.

    Every variable is prefixed with ``DISPATCH_``. This service owns its own
    database and role; it never reads incident tables directly.
    """

    model_config = SettingsConfigDict(env_prefix="DISPATCH_", env_file=".env", extra="ignore")

    service_name: str = "dispatch"
    environment: str = "local"
    log_level: str = "INFO"
    host: str = "0.0.0.0"
    port: int = Field(default=8004, ge=1, le=65535)

    database_url: str = "postgresql://dispatch:demo@localhost:5432/dispatch"
    rabbitmq_url: str = "amqp://demo:demo@localhost:5672/"

    readiness_timeout_seconds: float = Field(default=2.0, gt=0, le=30)
    # Capped exponential backoff + jitter for transient consumer failures.
    consumer_retry_base_seconds: float = Field(default=1.0, gt=0)
    consumer_retry_max_seconds: float = Field(default=60.0, gt=0)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
