"""Configuration read only from the environment, never from request input."""

from __future__ import annotations

from functools import lru_cache
from typing import Annotated
from uuid import UUID

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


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
    rabbitmq_url: str = "amqp://demo:demo@localhost:5672/"

    # Same DEMO-only signing inputs as identity, treated as a wire contract.
    # No runtime call to identity; see ADR-0015.
    jwt_secret: str = Field(
        default="demo_only_jwt_secret_change_me_12345", min_length=32
    )
    jwt_issuer: str = "identity-demo"
    jwt_audience: str = "emergency-rescue-demo"

    # DEMO-only dispatcher allow-list of opaque identity `sub` values.
    # No role claim in JWT and no runtime identity/registry call (ADR-0020).
    dispatcher_ids: Annotated[frozenset[UUID], NoDecode] = frozenset()

    @field_validator("dispatcher_ids", mode="before")
    @classmethod
    def parse_dispatcher_ids(cls, value: object) -> object:
        """Accept a comma-separated env value for local Compose/CLI use."""
        if isinstance(value, str):
            items = [item.strip() for item in value.split(",") if item.strip()]
            return frozenset(UUID(item) for item in items)
        return value

    readiness_timeout_seconds: float = Field(default=2.0, gt=0, le=30)

    # Outbox worker: bounded batches and capped exponential backoff + jitter keep
    # a broker outage from turning into a hot loop or synchronized retries.
    outbox_poll_interval_seconds: float = Field(default=2.0, gt=0, le=60)
    outbox_batch_size: int = Field(default=20, ge=1, le=500)
    outbox_retry_base_seconds: float = Field(default=1.0, gt=0)
    outbox_retry_max_seconds: float = Field(default=60.0, gt=0)


@lru_cache
def get_settings() -> Settings:
    """Cache settings so the process reads the environment once at startup."""
    return Settings()