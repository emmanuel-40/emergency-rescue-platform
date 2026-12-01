"""Invitation and membership response models owned by registry."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class InvitationCreate(BaseModel):
    """Invite by projected identity id; registry never stores an email here."""

    identity_id: uuid.UUID


class InvitationRead(BaseModel):
    """Public view of an invitation; no credentials are copied."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    invitee_identity_id: uuid.UUID
    invited_by: uuid.UUID
    status: str
    created_at: datetime
    responded_at: datetime | None


class MemberRead(BaseModel):
    """Organization-scoped role, not a global identity role."""

    model_config = ConfigDict(from_attributes=True)

    organization_id: uuid.UUID
    identity_id: uuid.UUID
    role: str
    joined_at: datetime
