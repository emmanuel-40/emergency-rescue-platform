"""Public representation of a registry projection row."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class ResidentRead(BaseModel):
    """No credentials and no identity-service fields are exposed here."""

    model_config = ConfigDict(from_attributes=True)

    identity_id: uuid.UUID
    role: str
    onboarding_status: str
    observed_at: datetime
    organization_id: uuid.UUID | None = None
    onboarding_decided_at: datetime | None = None
