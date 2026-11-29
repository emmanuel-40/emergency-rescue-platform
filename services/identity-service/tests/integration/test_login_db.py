"""Integration: register, log in, and use the token against the real database."""

from __future__ import annotations

import asyncio
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.core.config import get_settings
from app.core.tokens import create_access_token
from app.db.models import Identity, OutboxEvent
from app.db.session import build_engine, build_sessionmaker
from app.main import app

pytestmark = pytest.mark.integration


def test_login_issues_usable_token() -> None:
    email = f"demo-{uuid.uuid4()}@example.com"
    payload = {
        "email": email,
        "display_name": "DEMO Login",
        "password": "DemoPassw0rd!",
    }
    settings = get_settings()

    # The TestClient context manager runs the lifespan that opens the DB engine.
    with TestClient(app) as client:
        assert client.post("/v1/identities", json=payload).status_code == 201

        wrong = client.post(
            "/v1/auth/login", json={"email": email, "password": "WrongPassw0rd!"}
        )
        assert wrong.status_code == 401
        assert wrong.json()["detail"] == "invalid credentials"

        missing = client.post(
            "/v1/auth/login",
            json={
                "email": f"nobody-{uuid.uuid4()}@example.com",
                "password": "DemoPassw0rd!",
            },
        )
        assert missing.status_code == 401

        logged_in = client.post(
            "/v1/auth/login",
            json={"email": email, "password": "DemoPassw0rd!"},
        )
        assert logged_in.status_code == 200
        token_body = logged_in.json()
        assert token_body["token_type"] == "bearer"
        assert token_body["expires_in"] == settings.access_token_ttl_seconds
        token = token_body["access_token"]

        headers = {"Authorization": f"Bearer {token}"}
        me = client.get("/v1/identities/me", headers=headers)
        assert me.status_code == 200
        assert me.json()["email"] == email
        assert "password" not in me.json()
        assert "password_hash" not in me.json()

        expired = create_access_token(
            str(uuid.uuid4()), settings, ttl_seconds=-1
        )
        rejected = client.get(
            "/v1/identities/me", headers={"Authorization": f"Bearer {expired}"}
        )
        assert rejected.status_code == 401

    async def cleanup() -> None:
        engine = build_engine(get_settings())
        factory = build_sessionmaker(engine)
        async with factory() as session:
            await session.execute(
                delete(OutboxEvent).where(
                    OutboxEvent.aggregate_id.in_(
                        select(Identity.id).where(Identity.email == email)
                    )
                )
            )
            await session.execute(delete(Identity).where(Identity.email == email))
            await session.commit()
        await engine.dispose()

    asyncio.run(cleanup())
