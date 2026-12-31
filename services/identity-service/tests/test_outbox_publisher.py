"""Envelope and backoff contracts, checked without a database or broker."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime

from aio_pika import DeliveryMode

from app.core.config import Settings
from app.db.models import OutboxEvent
from app.outbox.broker import build_message
from app.outbox.events import IDENTITY_REGISTERED
from app.outbox.publisher import backoff_delay


def demo_settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "outbox_retry_base_seconds": 1.0,
        "outbox_retry_max_seconds": 60.0,
    }
    values.update(overrides)
    return Settings(**values)  # type: ignore[arg-type]


def test_backoff_is_capped_and_non_negative() -> None:
    settings = demo_settings()
    assert backoff_delay(0, settings) == 0.0
    for attempts in (1, 2, 3, 10, 20):
        delay = backoff_delay(attempts, settings)
        upper = min(
            settings.outbox_retry_base_seconds * 2 ** (attempts - 1),
            settings.outbox_retry_max_seconds,
        )
        assert 0.0 <= delay <= upper


def test_message_envelope_has_id_and_no_credentials() -> None:
    event_id = uuid.uuid4()
    aggregate_id = uuid.uuid4()
    event = OutboxEvent(
        id=event_id,
        event_type=IDENTITY_REGISTERED,
        aggregate_id=aggregate_id,
        payload={"identity_id": str(aggregate_id), "role": "citizen"},
        occurred_at=datetime.now(tz=UTC),
        attempts=0,
    )
    message = build_message(event)
    body = json.loads(message.body)

    assert message.delivery_mode == DeliveryMode.PERSISTENT
    assert message.message_id == str(event_id)
    assert message.content_type == "application/json"
    assert body["event_id"] == str(event_id)
    assert body["event_type"] == IDENTITY_REGISTERED
    assert body["payload"] == {"identity_id": str(aggregate_id), "role": "citizen"}
    assert "email" not in body["payload"]
    assert "password" not in body
