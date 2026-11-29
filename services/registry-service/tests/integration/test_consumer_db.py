"""Integration: one broker event becomes exactly one registry row."""

from __future__ import annotations

import asyncio
import json
import uuid
from datetime import UTC, datetime

import aio_pika
import pytest
from aio_pika import ExchangeType, Message
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.consumer.events import IDENTITY_REGISTERED
from app.consumer.worker import EXCHANGE_NAME, QUEUE_NAME, consume_once
from app.core.config import get_settings
from app.db.models import Resident
from app.db.session import build_engine, build_sessionmaker
from app.main import app

pytestmark = pytest.mark.integration


def test_event_is_projected_idempotently() -> None:
    settings = get_settings()
    identity_id = uuid.uuid4()
    event_id = uuid.uuid4()
    body = json.dumps(
        {
            "event_id": str(event_id),
            "event_type": IDENTITY_REGISTERED,
            "occurred_at": datetime.now(tz=UTC).isoformat(),
            "payload": {
                "identity_id": str(identity_id),
                "role": "citizen",
                "email": "demo@example.com",
            },
        }
    ).encode("utf-8")

    # Publish twice: at-least-once delivery must still yield one projection.
    async def scenario() -> None:
        connection = await aio_pika.connect_robust(settings.rabbitmq_url)
        try:
            channel = await connection.channel()
            exchange = await channel.declare_exchange(
                EXCHANGE_NAME, ExchangeType.TOPIC, durable=True
            )
            queue = await channel.declare_queue(QUEUE_NAME, durable=True)
            await queue.bind(exchange, routing_key=IDENTITY_REGISTERED)
            await queue.purge()
            for _ in range(2):
                await exchange.publish(
                    Message(body=body, content_type="application/json"),
                    routing_key=IDENTITY_REGISTERED,
                )
        finally:
            await connection.close()

        engine = build_engine(settings)
        factory = build_sessionmaker(engine)
        try:
            assert await consume_once(factory, settings) is True
            assert await consume_once(factory, settings) is False

            async with factory() as session:
                rows = (
                    await session.execute(
                        select(Resident).where(Resident.identity_id == identity_id)
                    )
                ).scalars().all()
                assert len(rows) == 1
                assert rows[0].source_event_id == event_id
                assert rows[0].role == "citizen"
                assert rows[0].onboarding_status == "pending"
        finally:
            await engine.dispose()

    asyncio.run(scenario())

    with TestClient(app) as client:
        response = client.get("/v1/residents")
        assert response.status_code == 200
        projected = [
            row for row in response.json() if row["identity_id"] == str(identity_id)
        ]
        assert len(projected) == 1
        assert projected[0]["role"] == "citizen"
        assert "email" not in projected[0]

    async def cleanup() -> None:
        engine = build_engine(settings)
        factory = build_sessionmaker(engine)
        async with factory() as session:
            await session.execute(
                delete(Resident).where(Resident.identity_id == identity_id)
            )
            await session.commit()
        await engine.dispose()

        connection = await aio_pika.connect_robust(settings.rabbitmq_url)
        try:
            channel = await connection.channel()
            queue = await channel.declare_queue(QUEUE_NAME, durable=True)
            await queue.purge()
        finally:
            await connection.close()

    asyncio.run(cleanup())
