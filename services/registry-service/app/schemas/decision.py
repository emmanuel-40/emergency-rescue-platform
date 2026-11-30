"""Onboarding decision request model."""

from __future__ import annotations

import uuid
from typing import Literal

from pydantic import BaseModel, Field


class DecisionCreate(BaseModel):
    """An owner moves a pending resident into one terminal onboarding state."""

    organization_id: uuid.UUID
    status: Literal["onboarded", "rejected"]
    reason: str | None = Field(default=None, max_length=200)
