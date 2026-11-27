"""Real dependency probes for /health/ready.

Postgres and RabbitMQ are critical: without them this service cannot satisfy
its contract. Redis is optional: losing it degrades future GPS caching and
realtime fan-out, but identity requests still work. Probes open short-lived
connections so readiness reflects current state rather than a cached pool,
and every probe is bounded so a hung dependency cannot hang the endpoint.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import TypedDict

import aio_pika
import asyncpg
from redis import asyncio as aioredis

from app.core.config import Settings

Probe = Callable[[str, float], Awaitable[None]]


@dataclass(frozen=True)
class DependencyReport:
    name: str
    ok: bool
    critical: bool
    error: str | None = None


class DependencyStatus(TypedDict):
    ok: bool
    critical: bool
    error: str | None


class ReadinessPayload(TypedDict):
    status: str
    dependencies: dict[str, DependencyStatus]


async def _probe_postgres(url: str, timeout: float) -> None:
    connection = await asyncpg.connect(url, timeout=timeout)
    try:
        await asyncio.wait_for(connection.execute("SELECT 1"), timeout=timeout)
    finally:
        await connection.close()


async def _probe_redis(url: str, timeout: float) -> None:
    # redis 6.x does not annotate from_url's return type; the call is safe.
    client = aioredis.from_url(  # type: ignore[no-untyped-call]
        url, socket_connect_timeout=timeout, socket_timeout=timeout
    )
    try:
        await asyncio.wait_for(client.ping(), timeout=timeout)
    finally:
        await client.aclose()


async def _probe_rabbitmq(url: str, timeout: float) -> None:
    connection = await asyncio.wait_for(
        aio_pika.connect_robust(url, timeout=timeout), timeout=timeout
    )
    await connection.close()


async def _run(
    name: str, critical: bool, probe: Probe, url: str, timeout: float
) -> DependencyReport:
    try:
        await asyncio.wait_for(probe(url, timeout), timeout=timeout + 0.5)
        return DependencyReport(name=name, ok=True, critical=critical)
    except Exception as exc:
        # Only the exception type is kept: messages can contain URLs with
        # credentials, which must never reach logs or HTTP responses.
        return DependencyReport(
            name=name, ok=False, critical=critical, error=type(exc).__name__
        )


async def check_dependencies(settings: Settings) -> list[DependencyReport]:
    """Probe all dependencies concurrently; one slow one cannot block the rest."""
    timeout = settings.readiness_timeout_seconds
    reports = await asyncio.gather(
        _run("postgres", True, _probe_postgres, settings.database_url, timeout),
        _run("redis", False, _probe_redis, settings.redis_url, timeout),
        _run("rabbitmq", True, _probe_rabbitmq, settings.rabbitmq_url, timeout),
    )
    return list(reports)


def build_readiness(
    reports: list[DependencyReport],
) -> tuple[int, ReadinessPayload]:
    """Turn probe results into an HTTP status and a stable response body."""
    critical_down = any(r.critical and not r.ok for r in reports)
    optional_down = any(not r.critical and not r.ok for r in reports)
    if critical_down:
        status = "unavailable"
        code = 503
    elif optional_down:
        status = "degraded"
        code = 200
    else:
        status = "ready"
        code = 200
    dependencies: dict[str, DependencyStatus] = {
        r.name: {"ok": r.ok, "critical": r.critical, "error": r.error}
        for r in reports
    }
    return code, {"status": status, "dependencies": dependencies}
