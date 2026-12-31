"""Consume identity events into registry's own database.

The queue is durable and binding is idempotent. Each message is acked only
after the projection commits, and the primary key on ``identity_id`` makes a
redelivered event harmless. Postgres failures nack with requeue after a short
pause so a transient outage cannot spin the worker. See ADR-0011.
"""

from __future__ import annotations

import asyncio
import logging
import random
from typing import Any, cast

import aio_pika
from aio_pika import ExchangeType
from aio_pika.abc import AbstractChannel, AbstractIncomingMessage, AbstractQueue
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.engine import CursorResult
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.consumer.events import (
    IDENTITY_REGISTERED,
    IdentityRegistered,
    parse_identity_registered,
)
from app.core.config import Settings, get_settings
from app.core.logging import CORRELATION_ID, configure_logging
from app.db.models import Resident
from app.db.session import build_engine, build_sessionmaker


def backoff_delay(failed_attempts: int, settings: Settings) -> float:
    """Capped exponential delay with full jitter to avoid synchronized retries."""
    if failed_attempts < 1:
        return 0.0
    upper: float = settings.consumer_retry_base_seconds * 2 ** (failed_attempts - 1)
    upper = min(upper, settings.consumer_retry_max_seconds)
    return random.uniform(0.0, upper)

# Duplicated constant: the exchange name is a wire contract, not shared code.
EXCHANGE_NAME = "identity.events"
QUEUE_NAME = "registry.identity-events"

logger = logging.getLogger("registry.consumer")


async def project(
    factory: async_sessionmaker[AsyncSession], event: IdentityRegistered
) -> bool:
    """Insert the projection once; return True only for a new row."""
    async with factory() as session:
        statement = (
            pg_insert(Resident)
            .values(
                identity_id=event.identity_id,
                source_event_id=event.event_id,
                role=event.role,
                observed_at=event.occurred_at,
                onboarding_status="pending",
            )
            .on_conflict_do_nothing(index_elements=[Resident.identity_id])
        )
        result = await session.execute(statement)
        await session.commit()
        # execute() is typed as Result even for DML; ON CONFLICT leaves rowcount
        # at 0 when the identity was already projected.
        return cast(CursorResult[tuple[Any, ...]], result).rowcount == 1


async def handle_message(
    message: AbstractIncomingMessage,
    factory: async_sessionmaker[AsyncSession],
) -> bool:
    """Ack a handled message, including one that was a duplicate or invalid."""
    try:
        event = parse_identity_registered(message.body)
    except ValueError as exc:
        # Pydantic ValidationError is a ValueError: never retry a poison message.
        await message.ack()
        logger.warning("discarded invalid event", extra={"error": type(exc).__name__})
        return False

    token = CORRELATION_ID.set(str(event.event_id))
    try:
        inserted = await project(factory, event)
        # Log while the id is still set; resetting it before the log would
        # break the link back to identity's outbox event.
        logger.info(
            "event projected",
            extra={"inserted": inserted, "identity_id": str(event.identity_id)},
        )
    except Exception as exc:
        await message.nack(requeue=True)
        logger.warning("projection failed", extra={"error": type(exc).__name__})
        return False
    finally:
        CORRELATION_ID.reset(token)

    await message.ack()
    return inserted


async def _bound_queue(channel: AbstractChannel) -> AbstractQueue:
    exchange = await channel.declare_exchange(
        EXCHANGE_NAME, ExchangeType.TOPIC, durable=True
    )
    queue = await channel.declare_queue(QUEUE_NAME, durable=True)
    await queue.bind(exchange, routing_key=IDENTITY_REGISTERED)
    return queue


async def consume_once(
    factory: async_sessionmaker[AsyncSession],
    settings: Settings,
    timeout: float = 10.0,
) -> bool:
    """Consume exactly one message; used by the DB-backed integration test."""
    connection = await aio_pika.connect_robust(settings.rabbitmq_url)
    try:
        channel = await connection.channel()
        await channel.set_qos(prefetch_count=1)
        queue = await _bound_queue(channel)
        message = await queue.get(timeout=timeout)
        return await handle_message(message, factory)
    finally:
        await connection.close()


async def run(settings: Settings) -> None:
    """Consume until cancelled, then always close the broker and engine."""
    engine = build_engine(settings)
    factory = build_sessionmaker(engine)
    connection = await aio_pika.connect_robust(settings.rabbitmq_url)
    transient_failures = 0
    try:
        channel = await connection.channel()
        await channel.set_qos(prefetch_count=1)
        queue = await _bound_queue(channel)
        async with queue.iterator() as messages:
            async for message in messages:
                inserted = await handle_message(message, factory)
                if not inserted:
                    # Also covers invalid/poison messages; jittered backoff avoids a hot loop.
                    transient_failures += 1
                    await asyncio.sleep(backoff_delay(transient_failures, settings))
                else:
                    transient_failures = 0
    finally:
        await connection.close()
        await engine.dispose()


def main() -> None:
    """Configure JSON logging before the first connection attempt."""
    settings = get_settings()
    configure_logging(settings.log_level)
    asyncio.run(run(settings))


if __name__ == "__main__":
    main()
