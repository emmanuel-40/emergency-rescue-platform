"""Factories for incident outbox events.

Payloads carry identifiers/status only (no description, no PII) so a future
publisher can safely emit them without leaking report content.
"""

from __future__ import annotations

import uuid

from app.db.models import OutboxEvent

INCIDENT_REPORTED = "incident.reported"
INCIDENT_TRIAGED = "incident.triaged"
INCIDENT_RESOLVED = "incident.resolved"
INCIDENT_CANCELLED = "incident.cancelled"


def incident_status_changed(
    *,
    event_type: str,
    incident_id: uuid.UUID,
    actor_identity_id: uuid.UUID,
    status: str,
) -> OutboxEvent:
    """Build an outbox row committed in the same transaction as the state change."""
    return OutboxEvent(
        event_type=event_type,
        aggregate_id=incident_id,
        payload={
            "incident_id": str(incident_id),
            "actor_identity_id": str(actor_identity_id),
            "status": status,
        },
        attempts=0,
    )