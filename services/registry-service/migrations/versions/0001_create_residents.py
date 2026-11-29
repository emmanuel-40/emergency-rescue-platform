"""create registry residents projection

Revision ID: 0001
Revises:
Create Date: 2026-11-29

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "residents",
        sa.Column("identity_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("source_event_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("role", sa.String(length=32), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "onboarding_status",
            sa.String(length=24),
            nullable=False,
            server_default="pending",
        ),
        sa.CheckConstraint(
            "onboarding_status IN ('pending', 'onboarded', 'rejected')",
            name="ck_residents_onboarding_status",
        ),
    )


def downgrade() -> None:
    op.drop_table("residents")
