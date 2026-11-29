"""Registration validation and HTTP error mapping without a database."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import cast

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_session
from app.db.models import Identity
from app.main import app
from app.schemas.identity import IdentityCreate
from app.services.identities import (
    EmailAlreadyActiveError,
    hash_password,
    verify_password,
)

client = TestClient(app)


def test_argon2id_hash_roundtrip() -> None:
    digest = hash_password("DemoPassw0rd!")
    assert digest.startswith("$argon2id$")
    assert digest != "DemoPassw0rd!"
    assert verify_password(digest, "DemoPassw0rd!")
    assert not verify_password(digest, "WrongPassw0rd!")


def test_schema_rejects_weak_password_and_bad_email() -> None:
    with pytest.raises(ValidationError):
        IdentityCreate(email="not-an-email", display_name="DEMO", password="short")
    with pytest.raises(ValidationError):
        IdentityCreate(
            email="demo@example.com", display_name="DEMO", password="short"
        )


def test_duplicate_email_maps_to_http_409(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_create(
        session: AsyncSession, payload: IdentityCreate
    ) -> Identity:
        raise EmailAlreadyActiveError

    # The mocked service never touches the session, so no real DB is needed.
    async def fake_session() -> AsyncIterator[AsyncSession]:
        yield cast(AsyncSession, object())

    monkeypatch.setattr("app.api.identities.create_identity", fake_create)
    app.dependency_overrides[get_session] = fake_session
    try:
        response = client.post(
            "/v1/identities",
            json={
                "email": "demo@example.com",
                "display_name": "DEMO",
                "password": "DemoPassw0rd!",
            },
        )
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 409
    assert response.json()["detail"] == "email already used by an active identity"
