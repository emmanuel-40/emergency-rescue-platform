"""Login and protected-endpoint wiring without a database."""

from __future__ import annotations

from collections.abc import AsyncIterator, Iterator
from typing import cast

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_session
from app.main import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def stub_session() -> Iterator[None]:
    """Dependencies resolve before validation, so both tests need a dummy."""
    async def fake_session() -> AsyncIterator[AsyncSession]:
        yield cast(AsyncSession, object())

    app.dependency_overrides[get_session] = fake_session
    yield
    app.dependency_overrides.clear()


def test_me_requires_a_bearer_token() -> None:
    response = client.get("/v1/identities/me")
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_login_rejects_bad_email_shape() -> None:
    response = client.post(
        "/v1/auth/login", json={"email": "not-an-email", "password": "DemoPassw0rd!"}
    )
    assert response.status_code == 422
