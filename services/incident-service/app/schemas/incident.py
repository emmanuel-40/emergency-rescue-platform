"""Incident request and response models owned by the incident service."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

IncidentType = Literal["fire", "medical", "collision", "other"]
IncidentStatus = Literal["reported", "triaged", "resolved", "cancelled"]


class IncidentCreate(BaseModel):
    """Bounded DEMO intake payload; dispatch is added later."""

    incident_type: IncidentType
    description: str = Field(min_length=10, max_length=5000)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)

    @model_validator(mode="after")
    def validate_location_pair(self) -> IncidentCreate:
        """Require both WGS84 coordinates or neither; omitting location is valid."""
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("latitude and longitude must be provided together")
        return self


class IncidentRead(BaseModel):
    """Public view of a row the authenticated actor is allowed to see."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    reporter_identity_id: uuid.UUID
    incident_type: IncidentType
    description: str
    status: IncidentStatus
    created_at: datetime
    latitude: float | None = None
    longitude: float | None = None


class IncidentStatusEventRead(BaseModel):
    """Public audit event for an incident the actor is allowed to view."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    incident_id: uuid.UUID
    actor_identity_id: uuid.UUID
    from_status: IncidentStatus | None
    to_status: IncidentStatus
    created_at: datetime
