"""Wire-format validation, checked without a database or broker."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime

import pytest

from app.consumer.events import IDENTITY_REGISTERED, parse_identity_registered


def body(
    *,
    event_type: str = IDENTITY_REGISTERED,
    payload: dict[str, object] | None = None,
    event_id: uuid.UUID | None = None,
) -> bytes:
    return json.dumps(
        {
            "event_id": str(event_id or uuid.uuid4()),
            "event_type": event_type,
            "occurred_at": datetime.now(tz=UTC).isoformat(),
            "payload": payload if payload is not None else {
                "identity_id": str(uuid.uuid4()),
                "role": "citizen",
            },
        }
    ).encode("utf-8")


def test_valid_event_is_parsed() -> None:
    event = parse_identity_registered(body())
    assert event.role == "citizen"
    assert isinstance(event.identity_id, uuid.UUID)
    assert isinstance(event.event_id, uuid.UUID)


def test_wrong_event_type_is_rejected() -> None:
    with pytest.raises(ValueError):
        parse_identity_registered(body(event_type="identity.deleted"))


def test_missing_identity_id_is_rejected() -> None:
    with pytest.raises(ValueError):
        parse_identity_registered(body(payload={"role": "citizen"}))


def test_extra_payload_fields_are_not_projected() -> None:
    identity_id = uuid.uuid4()
    raw = body(
        payload={
            "identity_id": str(identity_id),
            "role": "citizen",
            "email": "demo@example.com",
            "password_hash": "not-a-real-hash",
        }
    )
    event = parse_identity_registered(raw)
    assert event.identity_id == identity_id
    assert "email" not in vars(event)
    assert "password_hash" not in vars(event)
