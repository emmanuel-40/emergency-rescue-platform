"""add organizations and onboarding decisions

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-30

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "organizations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("display_name", sa.String(length=120), nullable=False),
        sa.Column("owner_identity_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.UniqueConstraint("owner_identity_id", name="uq_organizations_owner"),
    )
    op.add_column(
        "residents",
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "residents",
        sa.Column("onboarding_decided_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_residents_organization",
        "residents",
        "organizations",
        ["organization_id"],
        ["id"],
    )
    op.create_foreign_key(
        "fk_organizations_owner",
        "organizations",
        "residents",
        ["owner_identity_id"],
        ["identity_id"],
    )
    op.create_table(
        "onboarding_decisions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "resident_identity_id", postgresql.UUID(as_uuid=True), nullable=False
        ),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("actor_identity_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("from_status", sa.String(length=24), nullable=False),
        sa.Column("to_status", sa.String(length=24), nullable=False),
        sa.Column("reason", sa.String(length=200), nullable=True),
        sa.Column(
            "decided_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(
            ["resident_identity_id"], ["residents.identity_id"],
            name="fk_decisions_resident",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"], ["organizations.id"], name="fk_decisions_organization"
        ),
    )


def downgrade() -> None:
    op.drop_table("onboarding_decisions")
    op.drop_constraint("fk_organizations_owner", "organizations", type_="foreignkey")
    op.drop_constraint("fk_residents_organization", "residents", type_="foreignkey")
    op.drop_column("residents", "onboarding_decided_at")
    op.drop_column("residents", "organization_id")
    op.drop_table("organizations")
