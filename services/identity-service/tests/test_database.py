"""Schema and URL contracts, checked without a live database."""

from __future__ import annotations

from typing import cast

from sqlalchemy import Table

from app.core.config import Settings
from app.db.models import Identity
from app.db.session import database_url


def test_database_url_uses_asyncpg_driver() -> None:
    settings = Settings(database_url="postgresql://demo:demo@localhost:5432/identity")
    url = database_url(settings)
    assert url.drivername == "postgresql+asyncpg"
    assert url.database == "identity"


def test_identity_table_owns_expected_constraints() -> None:
    table = cast(Table, Identity.__table__)
    assert table.name == "identities"
    expected = {"id", "email", "display_name", "role", "is_active", "created_at"}
    assert expected <= {column.name for column in table.columns}
    assert "ck_identities_role" in {constraint.name for constraint in table.constraints}
    indexes = [index for index in table.indexes if index.name == "uq_identities_email_active"]
    assert len(indexes) == 1
    assert indexes[0].unique
