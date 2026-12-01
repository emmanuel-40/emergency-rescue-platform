"""add organization members and invitations

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-01

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "organization_members",
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("identity_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("role", sa.String(length=16), nullable=False),
        sa.Column(
            "joined_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint("role IN ('owner', 'manager')", name="ck_member_role"),
        sa.ForeignKeyConstraint(
            ["organization_id"], ["organizations.id"], name="fk_members_organization"
        ),
        sa.ForeignKeyConstraint(
            ["identity_id"], ["residents.identity_id"], name="fk_members_resident"
        ),
        sa.PrimaryKeyConstraint(
            "organization_id", "identity_id", name="pk_organization_members"
        ),
    )
    op.create_table(
        "organization_invitations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "invitee_identity_id", postgresql.UUID(as_uuid=True), nullable=False
        ),
        sa.Column("invited_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="pending"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("responded_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('pending', 'accepted', 'revoked')",
            name="ck_invitation_status",
        ),
        sa.UniqueConstraint(
            "organization_id", "invitee_identity_id", name="uq_invitation_per_org"
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"], ["organizations.id"], name="fk_invitations_organization"
        ),
        sa.ForeignKeyConstraint(
            ["invitee_identity_id"],
            ["residents.identity_id"],
            name="fk_invitations_invitee",
        ),
        sa.ForeignKeyConstraint(
            ["invited_by"], ["residents.identity_id"], name="fk_invitations_inviter"
        ),
    )
    # Backfill existing organizations so authorization has one source of truth.
    op.execute(
        sa.text(
            "INSERT INTO organization_members (organization_id, identity_id, role) "
            "SELECT id, owner_identity_id, 'owner' FROM organizations"
        )
    )


def downgrade() -> None:
    op.drop_table("organization_invitations")
    op.drop_table("organization_members")
