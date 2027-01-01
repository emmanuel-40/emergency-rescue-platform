"""Consume incident.events into dispatch-owned projection (idempotent)."""

from __future__ import annotations

import asyncio
import logging
import random
from typing import Any, cast

import aio_pika
from aio_pika import ExchangeType
from aio_pika.abc import AbstractChannel, AbstractIncomingMessage, AbstractQueue
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.engine import CursorResult
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.consumer.events import (
    INCIDENT_EVENT_TYPES,
    IncidentStatusChanged,
    parse_incident_status_changed,
)
from app.core.config import Settings, get_settings
from app.core.logging import CORRELATION_ID, configure_logging
from app.db.models import DispatchIncidentProjection, InboxEvent
from app.db.session import build_engine, build_sessionmaker

EXCHANGE_NAME = "incident.events"
QUEUE_NAME = "dispatch.incident-projection"

logger = logging.getLogger("dispatch.consumer")


def backoff_delay(failed_attempts: int, settings: Settings) -> float:
    if failed_attempts < 1:
        return 0.0
    upper: float = settings.consumer_retry_base_seconds * 2 ** (failed_attempts - 1)
    upper = min(upper, settings.consumer_retry_max_seconds)
    return random.uniform(0.0, upper)


async def project_status_changed(session: AsyncSession, event: IncidentStatusChanged) -> bool:
    """Apply event once; dedupe by event_id (inbox). Returns True if applied/new."""
    # Deduplicate by event_id first (at-least-once delivery safe).
    inbox = (
        pg_insert(InboxEvent)
        .values(
            event_id=event.event_id,
            event_type=event.event_type,
            aggregate_id=event.incident_id,
            payload={
                "incident_id": str(event.incident_id),
                "actor_identity_id": str(event.actor_identity_id),
                "status": event.status,
            },
            occurred_at=event.occurred_at,
        )
        .on_conflict_do_nothing(index_elements=[InboxEvent.event_id])
    )
    inbox_result = cast(CursorResult[Any], await session.execute(inbox))
    if inbox_result.rowcount == 0:
        return False

    existing = (
        await session.execute(
            select(DispatchIncidentProjection).where(
                DispatchIncidentProjection.incident_id == event.incident_id
            )
        )
    ).scalar_one_or_none()
    if existing is None:
        session.add(
            DispatchIncidentProjection(
                incident_id=event.incident_id,
                status=event.status,
                reporter_identity_id=event.actor_identity_id
                if event.event_type == "incident.reported"
                else None,
                last_event_id=event.event_id,
                last_event_type=event.event_type,
                updated_at=event.occurred_at,
            )
        )
    else:
        # Simple last-write by occurred_at; inbox prevents duplicate event reapply.
        if event.occurred_at >= existing.updated_at:
            existing.status = event.status
            existing.last_event_id = event.event_id
            existing.last_event_type = event.event_type
            existing.updated_at = event.occurred_at
            if event.event_type == "incident.reported":
                existing.reporter_identity_id = event.actor_identity_id
    return True


async def handle_message(
    message: AbstractIncomingMessage,
    factory: async_sessionmaker[AsyncSession],
) -> bool:
    """Return False only when the message was requeued for a transient retry."""
    try:
        event = parse_incident_status_changed(message.body)
    except ValueError as exc:
        # Poison message: ack to avoid infinite redelivery.
        await message.ack()
        logger.warning("discarded invalid incident event: %s", exc)
        return True

    token = CORRELATION_ID.set(str(event.event_id))
    try:
        async with factory() as session:
            applied = await project_status_changed(session, event)
            await session.commit()
        logger.info(
            "incident event handled",
            extra={
                "event_id": str(event.event_id),
                "event_type": event.event_type,
                "incident_id": str(event.incident_id),
                "applied": applied,
            },
        )
    except Exception as exc:
        await message.nack(requeue=True)
        logger.warning("projection failed", extra={"error": type(exc).__name__})
        return False
    finally:
        CORRELATION_ID.reset(token)

    await message.ack()
    return True


async def _bound_queue(channel: AbstractChannel) -> AbstractQueue:
    exchange = await channel.declare_exchange(EXCHANGE_NAME, ExchangeType.TOPIC, durable=True)
    queue = await channel.declare_queue(QUEUE_NAME, durable=True)
    for event_type in sorted(INCIDENT_EVENT_TYPES):
        await queue.bind(exchange, routing_key=event_type)
    return queue


async def consume_once(
    factory: async_sessionmaker[AsyncSession],
    settings: Settings,
    timeout: float = 10.0,
) -> bool:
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
                applied = await handle_message(message, factory)
                if not applied:
                    transient_failures += 1
                    await asyncio.sleep(backoff_delay(transient_failures, settings))
                else:
                    transient_failures = 0
    finally:
        await connection.close()
        await engine.dispose()


def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    asyncio.run(run(settings))


if __name__ == "__main__":
    main()
