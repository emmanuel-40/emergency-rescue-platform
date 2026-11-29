"""Integration: an outbox row reaches RabbitMQ and is marked published."""

from __future__ import annotations

import asyncio
import json
import uuid

import aio_pika
import pytest
from aio_pika import ExchangeType
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.core.config import get_settings
from app.db.models import Identity, OutboxEvent
from app.db.session import build_engine, build_sessionmaker
from app.main import app
from app.outbox.broker import EXCHANGE_NAME, RabbitMQBroker
from app.outbox.events import IDENTITY_REGISTERED
from app.outbox.publisher import PublishResult, publish_pending

pytestmark = pytest.mark.integration


def test_pending_event_is_delivered_and_marked() -> None:
    email = f"demo-{uuid.uuid4()}@example.com"
    request = {
        "email": email,
        "display_name": "DEMO Publisher",
        "password": "DemoPassw0rd!",
    }
    settings = get_settings()

    # The context manager runs the lifespan that opens the app's DB engine.
    with TestClient(app) as client:
        created = client.post("/v1/identities", json=request)
        assert created.status_code == 201
        identity_id = uuid.UUID(created.json()["id"])

    engine = build_engine(settings)
    factory = build_sessionmaker(engine)
    broker = RabbitMQBroker(settings.rabbitmq_url)
    queue_name = f"demo.outbox.it.{uuid.uuid4()}"

    async def scenario() -> None:
        await broker.connect()
        connection = await aio_pika.connect_robust(settings.rabbitmq_url)
        try:
            channel = await connection.channel(publisher_confirms=True)
            exchange = await channel.declare_exchange(
                EXCHANGE_NAME, ExchangeType.TOPIC, durable=True
            )
            queue = await channel.declare_queue(
                queue_name, durable=False, auto_delete=True, exclusive=True
            )
            await queue.bind(exchange, routing_key=IDENTITY_REGISTERED)

            result = await publish_pending(factory, broker.publish, settings)
            assert isinstance(result, PublishResult)
            assert result.claimed >= 1
            assert result.failed == 0
            assert result.published >= 1

            message = await queue.get(timeout=10)
            await message.ack()
            body = json.loads(message.body)
            assert message.routing_key == IDENTITY_REGISTERED
            assert message.message_id == body["event_id"]
            assert body["event_type"] == IDENTITY_REGISTERED
            assert body["payload"] == {
                "identity_id": str(identity_id),
                "role": "citizen",
            }
            assert "email" not in body["payload"]
            assert "password" not in body["payload"]

            # Asyncpg connections belong to this loop, so verify here too.
            async with factory() as session:
                events = (
                    await session.execute(
                        select(OutboxEvent).where(
                            OutboxEvent.aggregate_id == identity_id
                        )
                    )
                ).scalars().all()
                assert len(events) == 1
                assert events[0].published_at is not None
                assert events[0].attempts == 0
        finally:
            # Cleanup uses the same loop and runs even if an assertion fails.
            async with factory() as session:
                await session.execute(
                    delete(OutboxEvent).where(OutboxEvent.aggregate_id == identity_id)
                )
                await session.execute(
                    delete(Identity).where(Identity.id == identity_id)
                )
                await session.commit()
            await connection.close()
            await broker.close()
            await engine.dispose()

    asyncio.run(scenario())
