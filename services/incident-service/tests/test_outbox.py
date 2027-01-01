"""Outbox event shape, checked without a database."""

from __future__ import annotations

import uuid

from app.outbox.events import (
    INCIDENT_CANCELLED,
    INCIDENT_REPORTED,
    INCIDENT_RESOLVED,
    INCIDENT_TRIAGED,
    incident_status_changed,
)


def test_incident_outbox_event_carries_ids_and_status_only() -> None:
    incident_id = uuid.uuid4()
    actor_id = uuid.uuid4()
    event = incident_status_changed(
        event_type=INCIDENT_TRIAGED,
        incident_id=incident_id,
        actor_identity_id=actor_id,
        status="triaged",
    )
    assert event.event_type == INCIDENT_TRIAGED
    assert event.aggregate_id == incident_id
    assert event.payload == {
        "incident_id": str(incident_id),
        "actor_identity_id": str(actor_id),
        "status": "triaged",
    }
    assert "description" not in event.payload
    assert event.published_at is None
    assert event.attempts == 0
    assert INCIDENT_REPORTED == "incident.reported"
    assert INCIDENT_CANCELLED == "incident.cancelled"
    assert INCIDENT_RESOLVED == "incident.resolved"
