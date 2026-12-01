"""create incident baseline table

Revision ID: 0001
Revises:
Create Date: 2026-12-01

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
        "incidents",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("reporter_identity_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("incident_type", sa.String(length=32), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column(
            "status", sa.String(length=16), nullable=False, server_default="reported"
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint(
            "status IN ('reported', 'triaged', 'resolved', 'cancelled')",
            name="ck_incidents_status",
        ),
    )
    op.create_index(
        "ix_incidents_reporter_identity_id",
        "incidents",
        ["reporter_identity_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_incidents_reporter_identity_id", table_name="incidents")
    op.drop_table("incidents")
