"""Envelope and backoff contracts, checked without a database or broker."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime

from aio_pika import DeliveryMode

from app.core.config import Settings
from app.db.models import OutboxEvent
from app.outbox.broker import build_message
from app.outbox.events import INCIDENT_REPORTED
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
    for attempts in (1, 2, 3, 10):
        delay = backoff_delay(attempts, settings)
        upper = min(
            settings.outbox_retry_base_seconds * 2 ** (attempts - 1),
            settings.outbox_retry_max_seconds,
        )
        assert 0.0 <= delay <= upper


def test_message_envelope_has_id_and_no_description() -> None:
    event_id = uuid.uuid4()
    aggregate_id = uuid.uuid4()
    event = OutboxEvent(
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
    message = build_message(event)
    body = json.loads(message.body)

    assert message.delivery_mode == DeliveryMode.PERSISTENT
    assert message.message_id == str(event_id)
    assert message.content_type == "application/json"
    assert body["event_id"] == str(event_id)
    assert body["event_type"] == INCIDENT_REPORTED
    assert body["payload"]["status"] == "reported"
    assert "description" not in body["payload"]
