"""add PostGIS location to incidents

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-31

"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Requires the postgis extension (created by docker/init/02-incident.sh).
    op.execute("ALTER TABLE incidents ADD COLUMN location geography(Point, 4326)")
    op.execute("CREATE INDEX ix_incidents_location ON incidents USING GIST (location)")


def downgrade() -> None:
    op.execute("DROP INDEX ix_incidents_location")
    op.execute("ALTER TABLE incidents DROP COLUMN location")
