"""Identity-owned tables. No other service may import or query these."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Index, String, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Identity(Base):
    """A simulated platform user. Never store real personal data here."""

    __tablename__ = "identities"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    # Never serialized: only the hash of a DEMO password is stored.
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(
        String(32), nullable=False, default="citizen", server_default="citizen"
    )
    is_active: Mapped[bool] = mapped_column(
        nullable=False, default=True, server_default=text("true")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )

    __table_args__ = (
        CheckConstraint(
            "role IN ('citizen', 'responder', 'dispatcher', 'admin')",
            name="ck_identities_role",
        ),
        # A deactivated identity frees its email for reuse.
        Index(
            "uq_identities_email_active",
            "email",
            unique=True,
            postgresql_where=text("is_active"),
        ),
    )
