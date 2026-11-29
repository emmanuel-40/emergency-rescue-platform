"""Validation of the event envelope registry accepts from the broker.

The schema is duplicated here on purpose: importing identity's models would
couple the services at the code level. The wire format is the only contract.
Invalid messages are discarded, not retried forever, so one bad DEMO message
cannot block the queue. See ADR-0010 and ADR-0011.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime

from pydantic import BaseModel, Field

IDENTITY_REGISTERED = "identity.registered"


class _Envelope(BaseModel):
    event_id: uuid.UUID
    event_type: str
    occurred_at: datetime
    payload: dict[str, object]


class _IdentityPayload(BaseModel):
    identity_id: uuid.UUID
    role: str = Field(min_length=1, max_length=32)


@dataclass(frozen=True)
class IdentityRegistered:
    """Only the fields registry is allowed to project."""

    event_id: uuid.UUID
    identity_id: uuid.UUID
    role: str
    occurred_at: datetime


def parse_identity_registered(body: bytes) -> IdentityRegistered:
    """Parse and validate one message body; raises ValueError if unusable."""
    envelope = _Envelope.model_validate_json(body)
    if envelope.event_type != IDENTITY_REGISTERED:
        raise ValueError(f"unexpected event type: {envelope.event_type}")
    payload = _IdentityPayload.model_validate(envelope.payload)
    return IdentityRegistered(
        event_id=envelope.event_id,
        identity_id=payload.identity_id,
        role=payload.role,
        occurred_at=envelope.occurred_at,
    )
