"""Organization request and response models owned by registry."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class OrganizationCreate(BaseModel):
    """One projected resident may own one DEMO organization."""

    display_name: str = Field(min_length=1, max_length=120)


class OrganizationRead(BaseModel):
    """Public view; no identity credentials are copied here."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    display_name: str
    owner_identity_id: uuid.UUID
    created_at: datetime
