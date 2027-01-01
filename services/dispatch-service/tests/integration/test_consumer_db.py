"""Integration: incident event projected idempotently into dispatch DB."""

from __future__ import annotations

import asyncio
import json
import uuid
from datetime import UTC, datetime

import aio_pika
import pytest
from aio_pika import ExchangeType, Message
from sqlalchemy import delete, select

from app.consumer.worker import EXCHANGE_NAME, QUEUE_NAME, consume_once
from app.core.config import get_settings
from app.db.models import DispatchIncidentProjection, InboxEvent
from app.db.session import build_engine, build_sessionmaker

pytestmark = pytest.mark.integration


def test_incident_event_is_projected_idempotently() -> None:
    settings = get_settings()
    incident_id = uuid.uuid4()
    event_id = uuid.uuid4()
    actor_id = uuid.uuid4()
    body = json.dumps({
        "event_id": str(event_id),
        "event_type": "incident.reported",
        "occurred_at": datetime.now(tz=UTC).isoformat(),
        "payload": {
            "incident_id": str(incident_id),
            "actor_identity_id": str(actor_id),
            "status": "reported",
        },
    }).encode()

    async def publish_twice() -> None:
        connection = await aio_pika.connect_robust(settings.rabbitmq_url)
        async with connection:
            channel = await connection.channel()
            exchange = await channel.declare_exchange(
                EXCHANGE_NAME, ExchangeType.TOPIC, durable=True
            )
            # Declare/bind queue before publish so messages are routed.
            queue = await channel.declare_queue(QUEUE_NAME, durable=True)
            await queue.bind(exchange, routing_key="incident.reported")
            # Drain stale messages from previous runs.
            while True:
                msg = await queue.get(fail=False)
                if msg is None:
                    break
                await msg.ack()
            message = Message(
                body=body,
                content_type="application/json",
                delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
            )
            await exchange.publish(message, routing_key="incident.reported")
            await exchange.publish(message, routing_key="incident.reported")

    asyncio.run(publish_twice())

    async def consume_and_check() -> None:
        engine = build_engine(settings)
        factory = build_sessionmaker(engine)
        await consume_once(factory, settings)
        await consume_once(factory, settings)
        async with factory() as session:
            rows = (
                await session.execute(
                    select(DispatchIncidentProjection).where(
                        DispatchIncidentProjection.incident_id == incident_id
                    )
                )
            ).scalars().all()
            assert len(rows) == 1
            assert rows[0].status == "reported"
            assert rows[0].last_event_type == "incident.reported"
            inbox = (
                await session.execute(select(InboxEvent).where(InboxEvent.event_id == event_id))
            ).scalars().all()
            assert len(inbox) == 1
            await session.execute(delete(InboxEvent).where(InboxEvent.event_id == event_id))
            await session.execute(
                delete(DispatchIncidentProjection).where(
                    DispatchIncidentProjection.incident_id == incident_id
                )
            )
            await session.commit()
        await engine.dispose()

    asyncio.run(consume_and_check())
