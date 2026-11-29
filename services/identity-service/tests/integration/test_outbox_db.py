"""Integration: registration and its event commit or roll back together."""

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
from app.outbox.events import IDENTITY_REGISTERED

pytestmark = pytest.mark.integration


def test_event_is_written_once_and_rolled_back_on_conflict() -> None:
    email = f"demo-{uuid.uuid4()}@example.com"
    payload = {
        "email": email,
        "display_name": "DEMO Outbox",
        "password": "DemoPassw0rd!",
    }

    # The TestClient context manager runs the lifespan that opens the DB engine.
    with TestClient(app) as client:
        created = client.post("/v1/identities", json=payload)
        assert created.status_code == 201
        identity_id = uuid.UUID(created.json()["id"])

        conflict = client.post("/v1/identities", json=payload)
        assert conflict.status_code == 409

    async def verify_and_cleanup() -> None:
        engine = build_engine(get_settings())
        factory = build_sessionmaker(engine)
        async with factory() as session:
            identities = (
                await session.execute(
                    select(Identity).where(Identity.email == email)
                )
            ).scalars().all()
            assert len(identities) == 1

            events = (
                await session.execute(
                    select(OutboxEvent).where(OutboxEvent.aggregate_id == identity_id)
                )
            ).scalars().all()
            assert len(events) == 1
            event = events[0]
            assert event.event_type == IDENTITY_REGISTERED
            assert event.payload == {
                "identity_id": str(identity_id),
                "role": "citizen",
            }
            assert "email" not in event.payload
            assert "password" not in event.payload
            assert event.published_at is None

            await session.execute(
                delete(OutboxEvent).where(OutboxEvent.aggregate_id == identity_id)
            )
            await session.execute(delete(Identity).where(Identity.id == identity_id))
            await session.commit()
        await engine.dispose()

    asyncio.run(verify_and_cleanup())
