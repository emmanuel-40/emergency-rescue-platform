"""Registry-owned tables. Identity never reads or imports these."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Resident(Base):
    """Local projection of a DEMO identity, built from an accepted event."""

    __tablename__ = "residents"

    identity_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True
    )
    # The event id is the natural deduplication key for at-least-once delivery.
    source_event_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    role: Mapped[str] = mapped_column(String(32), nullable=False)
    observed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    onboarding_status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="pending", server_default="pending"
    )

    __table_args__ = (
        CheckConstraint(
            "onboarding_status IN ('pending', 'onboarded', 'rejected')",
            name="ck_residents_onboarding_status",
        ),
    )
