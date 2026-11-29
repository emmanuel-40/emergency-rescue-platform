"""RabbitMQ adapter for identity's outbox events.

The exchange is durable and the messages are persistent, so a broker restart
does not discard a committed event. aio-pika channels run in publisher-confirm
mode: ``exchange.publish`` resolves only once the broker has accepted the
message. That is what makes the ``published_at`` mark in the outbox meaningful.
"""

from __future__ import annotations

import json
import logging

import aio_pika
from aio_pika import DeliveryMode, ExchangeType, Message
from aio_pika.abc import AbstractChannel, AbstractRobustConnection

from app.db.models import OutboxEvent

EXCHANGE_NAME = "identity.events"
EXCHANGE_TYPE = ExchangeType.TOPIC

logger = logging.getLogger("identity.outbox.broker")


def build_message(event: OutboxEvent) -> Message:
    """Serialize one event with a stable envelope and a deduplication id."""
    envelope = {
        "event_id": str(event.id),
        "event_type": event.event_type,
        "occurred_at": event.occurred_at.isoformat(),
        "payload": event.payload,
    }
    return Message(
        body=json.dumps(envelope, separators=(",", ":")).encode("utf-8"),
        content_type="application/json",
        delivery_mode=DeliveryMode.PERSISTENT,
        message_id=str(event.id),
    )


class RabbitMQBroker:
    """One connection and channel owned by the worker process."""

    def __init__(self, url: str) -> None:
        self._url = url
        self._connection: AbstractRobustConnection | None = None
        self._channel: AbstractChannel | None = None

    async def connect(self) -> None:
        """Open the connection and declare the exchange idempotently."""
        self._connection = await aio_pika.connect_robust(self._url)
        self._channel = await self._connection.channel(publisher_confirms=True)
        await self._channel.declare_exchange(
            EXCHANGE_NAME, EXCHANGE_TYPE, durable=True
        )

    async def publish(self, event: OutboxEvent) -> None:
        """Publish with the event type as the topic routing key."""
        channel = self._channel
        if channel is None:
            raise RuntimeError("broker is not connected")
        exchange = await channel.get_exchange(EXCHANGE_NAME)
        await exchange.publish(
            build_message(event),
            routing_key=event.event_type,
        )

    async def close(self) -> None:
        """Release the connection; aio-pika owns the channel lifetime."""
        if self._connection is not None:
            await self._connection.close()
            self._connection = None
            self._channel = None
