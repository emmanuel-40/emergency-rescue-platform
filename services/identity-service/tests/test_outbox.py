"""Outbox event shape, checked without a database."""

from __future__ import annotations

import uuid

from app.db.models import Identity
from app.outbox.events import IDENTITY_REGISTERED, identity_registered


def test_registered_event_carries_no_credentials() -> None:
    identity_id = uuid.uuid4()
    identity = Identity(
        id=identity_id,
        email="demo@example.com",
        display_name="DEMO",
        password_hash="not-a-real-hash",
        role="citizen",
    )
    event = identity_registered(identity)
    assert event.event_type == IDENTITY_REGISTERED
    assert event.aggregate_id == identity_id
    assert event.payload == {"identity_id": str(identity_id), "role": "citizen"}
    assert "email" not in event.payload
    assert "password" not in event.payload
    assert event.published_at is None
    assert event.attempts == 0
