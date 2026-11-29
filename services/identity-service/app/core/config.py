"""Configuration is read only from the environment, never from request input."""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings for this service.

    Every variable is prefixed with ``IDENTITY_``. Dependency URLs default to
    localhost for running the app directly from the service folder; Compose
    overrides them with container DNS names. All credentials here are DEMO-only.
    """

    model_config = SettingsConfigDict(
        env_prefix="IDENTITY_", env_file=".env", extra="ignore"
    )

    service_name: str = "identity"
    environment: str = "local"
    log_level: str = "INFO"
    host: str = "0.0.0.0"
    port: int = Field(default=8001, ge=1, le=65535)

    # DEMO-only defaults; Compose overrides all three with container DNS names.
    database_url: str = "postgresql://identity:demo@localhost:5432/identity"
    redis_url: str = "redis://localhost:6379/0"
    rabbitmq_url: str = "amqp://demo:demo@localhost:5672/"

    # Every outbound probe has a bound so a hung dependency cannot hang readiness.
    readiness_timeout_seconds: float = Field(default=2.0, gt=0, le=30)

    # DEMO-only signing key. Any real deployment must override this; the
    # default exists so the local Compose stack needs no secrets on disk.
    jwt_secret: str = Field(
        default="demo_only_jwt_secret_change_me_12345", min_length=32
    )
    jwt_issuer: str = "identity-demo"
    jwt_audience: str = "emergency-rescue-demo"
    access_token_ttl_seconds: int = Field(default=900, ge=30, le=86400)

    # Outbox worker: bounded batches and capped exponential backoff keep a
    # broker outage from turning into a hot loop or an unbounded retry storm.
    outbox_poll_interval_seconds: float = Field(default=2.0, gt=0, le=60)
    outbox_batch_size: int = Field(default=20, ge=1, le=500)
    outbox_retry_base_seconds: float = Field(default=1.0, gt=0)
    outbox_retry_max_seconds: float = Field(default=60.0, gt=0)


@lru_cache
def get_settings() -> Settings:
    """Cache settings so the process reads the environment once at startup."""
    return Settings()
