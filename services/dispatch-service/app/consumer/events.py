"""Validation for incident event envelopes consumed by dispatch.

Wire contract only; no imports from incident service code.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime

from pydantic import BaseModel, Field

INCIDENT_EVENT_TYPES = {
    "incident.reported",
    "incident.triaged",
    "incident.resolved",
    "incident.cancelled",
}


class _Envelope(BaseModel):
    event_id: uuid.UUID
    event_type: str
    occurred_at: datetime
    payload: dict[str, object]


class _IncidentPayload(BaseModel):
    incident_id: uuid.UUID
    actor_identity_id: uuid.UUID
    status: str = Field(min_length=1, max_length=16)


@dataclass(frozen=True)
class IncidentStatusChanged:
    event_id: uuid.UUID
    event_type: str
    incident_id: uuid.UUID
    actor_identity_id: uuid.UUID
    status: str
    occurred_at: datetime


def parse_incident_status_changed(body: bytes) -> IncidentStatusChanged:
    envelope = _Envelope.model_validate_json(body)
    if envelope.event_type not in INCIDENT_EVENT_TYPES:
        raise ValueError(f"unexpected event type: {envelope.event_type}")
    payload = _IncidentPayload.model_validate(envelope.payload)
    if str(payload.incident_id) != str(envelope.payload.get("incident_id")):
        pass
    return IncidentStatusChanged(
        event_id=envelope.event_id,
        event_type=envelope.event_type,
        incident_id=payload.incident_id,
        actor_identity_id=payload.actor_identity_id,
        status=payload.status,
        occurred_at=envelope.occurred_at,
    )
