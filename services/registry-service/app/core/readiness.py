"""Real dependency probes for registry's readiness endpoint.

Postgres and RabbitMQ are both critical: the API reads its own database and
the consumer cannot project events without the broker. Probes are bounded so
a hung dependency cannot hang the endpoint. See ADR-0003.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import TypedDict

import aio_pika
import asyncpg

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
        # Only the exception type: messages can contain URLs with credentials.
        return DependencyReport(
            name=name, ok=False, critical=critical, error=type(exc).__name__
        )


async def check_dependencies(settings: Settings) -> list[DependencyReport]:
    """Probe both dependencies concurrently."""
    timeout = settings.readiness_timeout_seconds
    reports = await asyncio.gather(
        _run("postgres", True, _probe_postgres, settings.database_url, timeout),
        _run("rabbitmq", True, _probe_rabbitmq, settings.rabbitmq_url, timeout),
    )
    return list(reports)


def build_readiness(
    reports: list[DependencyReport],
) -> tuple[int, ReadinessPayload]:
    """Turn probe results into an HTTP status and a stable response body."""
    unavailable = any(not report.ok for report in reports)
    dependencies: dict[str, DependencyStatus] = {
        report.name: {
            "ok": report.ok,
            "critical": report.critical,
            "error": report.error,
        }
        for report in reports
    }
    payload: ReadinessPayload = {
        "status": "unavailable" if unavailable else "ready",
        "dependencies": dependencies,
    }
    return (503 if unavailable else 200), payload
