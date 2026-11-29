"""Factories for events identity records in its own outbox.

Payloads carry identifiers and role only: no email, password or hash is copied
into a message that another service may eventually read.
"""

from __future__ import annotations

from app.db.models import Identity, OutboxEvent

IDENTITY_REGISTERED = "identity.registered"


def identity_registered(identity: Identity) -> OutboxEvent:
    """Build the event row that must commit with the identity itself."""
    return OutboxEvent(
        event_type=IDENTITY_REGISTERED,
        aggregate_id=identity.id,
        payload={"identity_id": str(identity.id), "role": identity.role},
        attempts=0,
    )
