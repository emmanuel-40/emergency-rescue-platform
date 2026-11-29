"""Integration: registration persists through the real Compose database."""

from __future__ import annotations

import asyncio
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.core.config import get_settings
from app.db.models import Identity, OutboxEvent
from app.db.session import build_engine, build_sessionmaker
from app.main import app

pytestmark = pytest.mark.integration


def test_registration_persists_and_conflicts() -> None:
    email = f"demo-{uuid.uuid4()}@example.com"
    payload = {
        "email": email,
        "display_name": "DEMO Integration",
        "password": "DemoPassw0rd!",
    }

    # The TestClient context manager runs the lifespan that opens the DB engine.
    with TestClient(app) as client:
        created = client.post("/v1/identities", json=payload)
        assert created.status_code == 201
        body = created.json()
        assert body["email"] == email
        assert "password" not in body
        assert "password_hash" not in body

        duplicate = client.post("/v1/identities", json=payload)
        assert duplicate.status_code == 409

    async def verify_and_cleanup() -> None:
        engine = build_engine(get_settings())
        factory = build_sessionmaker(engine)
        async with factory() as session:
            rows = (
                await session.execute(select(Identity).where(Identity.email == email))
            ).scalars().all()
            assert len(rows) == 1
            assert rows[0].password_hash.startswith("$argon2id$")
            assert rows[0].password_hash != payload["password"]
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

    asyncio.run(verify_and_cleanup())
