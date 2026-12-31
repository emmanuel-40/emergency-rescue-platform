"""Relay committed outbox rows to RabbitMQ, at least once.

A single short transaction claims a bounded batch, publishes it and records
the outcome. The lock is held across the network call: that is acceptable for
one DEMO worker and gives us a simple, atomic claim without a lease column.
If the process dies after the broker accepts but before the commit, the event
is delivered twice, so consumers must deduplicate on ``event_id``.
"""

from __future__ import annotations

import logging
import random
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.db.models import OutboxEvent

logger = logging.getLogger("identity.outbox.publisher")

Publish = Callable[[OutboxEvent], Awaitable[None]]


@dataclass(frozen=True)
class PublishResult:
    """Counters for one bounded pass over the pending queue."""

    claimed: int
    published: int
    failed: int


def backoff_delay(failed_attempts: int, settings: Settings) -> float:
    """Capped exponential delay with full jitter to avoid synchronized retries."""
    if failed_attempts < 1:
        return 0.0
    upper: float = settings.outbox_retry_base_seconds * 2 ** (failed_attempts - 1)
    upper = min(upper, settings.outbox_retry_max_seconds)
    # Full jitter in [0, upper] keeps retries bounded but de-synchronized.
    return random.uniform(0.0, upper)


async def publish_pending(
    factory: async_sessionmaker[AsyncSession],
    publish: Publish,
    settings: Settings,
) -> PublishResult:
    """Claim, publish and mark one batch; a failure only records a retry."""
    now = datetime.now(tz=UTC)
    async with factory() as session:
        rows = (
            await session.execute(
                select(OutboxEvent)
                .where(
                    OutboxEvent.published_at.is_(None),
                    OutboxEvent.next_attempt_at <= now,
                )
                .order_by(OutboxEvent.next_attempt_at, OutboxEvent.occurred_at)
                .limit(settings.outbox_batch_size)
                .with_for_update(skip_locked=True)
            )
        ).scalars().all()

        published = 0
        failed = 0
        for event in rows:
            try:
                await publish(event)
            except Exception as exc:
                # Only the class name: broker errors can embed URLs/credentials.
                event.attempts += 1
                event.last_error = type(exc).__name__
                event.next_attempt_at = now + timedelta(
                    seconds=backoff_delay(event.attempts, settings)
                )
                failed += 1
                logger.warning(
                    "outbox publish failed",
                    extra={
                        "event_id": str(event.id),
                        "error": type(exc).__name__,
                        "attempts": event.attempts,
                    },
                )
            else:
                event.published_at = datetime.now(tz=UTC)
                event.last_error = None
                published += 1

        await session.commit()

    return PublishResult(claimed=len(rows), published=published, failed=failed)
