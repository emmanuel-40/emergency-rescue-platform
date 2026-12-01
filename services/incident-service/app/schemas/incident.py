"""Incident request and response models owned by the incident service."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

IncidentType = Literal["fire", "medical", "collision", "other"]
IncidentStatus = Literal["reported", "triaged", "resolved", "cancelled"]


class IncidentCreate(BaseModel):
    """Bounded DEMO intake payload; location and dispatch are added later."""

    incident_type: IncidentType
    description: str = Field(min_length=10, max_length=5000)


class IncidentRead(BaseModel):
    """Public view of a row the authenticated actor is allowed to see."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    reporter_identity_id: uuid.UUID
    incident_type: IncidentType
    description: str
    status: IncidentStatus
    created_at: datetime
