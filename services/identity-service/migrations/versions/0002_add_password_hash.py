"""add identity password hash

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-29

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "identities", sa.Column("password_hash", sa.String(length=255), nullable=True)
    )
    # Backfill any pre-existing DEMO row before enforcing NOT NULL.
    op.execute("UPDATE identities SET password_hash = '' WHERE password_hash IS NULL")
    op.alter_column("identities", "password_hash", nullable=False)


def downgrade() -> None:
    op.drop_column("identities", "password_hash")
