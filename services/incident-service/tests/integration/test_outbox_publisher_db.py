"""Integration: incident outbox publisher relays rows to RabbitMQ and marks them."""

from __future__ import annotations

import asyncio
import json
import uuid
from datetime import UTC, datetime

import aio_pika
import pytest
from aio_pika import ExchangeType
from sqlalchemy import delete, select

from app.core.config import get_settings
from app.db.models import OutboxEvent
from app.db.session import build_engine, build_sessionmaker
from app.outbox.broker import EXCHANGE_NAME, RabbitMQBroker
from app.outbox.events import INCIDENT_REPORTED
from app.outbox.publisher import publish_pending

pytestmark = pytest.mark.integration


def test_publish_pending_publishes_and_marks_row() -> None:
    settings = get_settings()
    aggregate_id = uuid.uuid4()
    event_id = uuid.uuid4()
    queue_name = f"test.incident.outbox.{uuid.uuid4().hex[:8]}"

    async def publish_and_cleanup() -> None:
        engine = build_engine(settings)
        factory = build_sessionmaker(engine)
        connection = await aio_pika.connect_robust(settings.rabbitmq_url)
        channel = await connection.channel()
        exchange = await channel.declare_exchange(EXCHANGE_NAME, ExchangeType.TOPIC, durable=True)
        queue = await channel.declare_queue(queue_name, exclusive=True, auto_delete=True)
        await queue.bind(exchange, routing_key=INCIDENT_REPORTED)

        # Seed one unpublished outbox row (DEMO payload, IDs/status only).
        async with factory() as session:
            session.add(
                OutboxEvent(
                    id=event_id,
                    event_type=INCIDENT_REPORTED,
                    aggregate_id=aggregate_id,
                    payload={
                        "incident_id": str(aggregate_id),
                        "actor_identity_id": str(uuid.uuid4()),
                        "status": "reported",
                    },
                    occurred_at=datetime.now(tz=UTC),
                    attempts=0,
                )
            )
            await session.commit()

        broker = RabbitMQBroker(settings.rabbitmq_url)
        await broker.connect()
        try:
            result = await publish_pending(factory, broker.publish, settings)
            assert result.claimed == 1
            assert result.published == 1
            assert result.failed == 0

            message = await queue.get(timeout=5)
            body = json.loads(message.body)
            await message.ack()

            assert body["event_id"] == str(event_id)
            assert body["event_type"] == INCIDENT_REPORTED
            assert body["payload"]["incident_id"] == str(aggregate_id)
            assert body["payload"]["status"] == "reported"
            assert "description" not in body["payload"]

            # Second pass should not republish a marked row.
            result2 = await publish_pending(factory, broker.publish, settings)
            assert result2.claimed == 0
            assert result2.published == 0
        finally:
            await broker.close()

        async with factory() as session:
            row = (
                await session.execute(select(OutboxEvent).where(OutboxEvent.id == event_id))
            ).scalar_one()
            assert row.published_at is not None
            assert row.attempts == 0
            await session.execute(delete(OutboxEvent).where(OutboxEvent.id == event_id))
            await session.commit()

        await connection.close()
        await engine.dispose()

    asyncio.run(publish_and_cleanup())
