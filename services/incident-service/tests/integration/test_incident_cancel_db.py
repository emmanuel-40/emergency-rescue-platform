"""Integration: incident cancellation is actor-scoped and transition-checked."""

from __future__ import annotations

import asyncio
import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

from app.core.config import Settings
from app.core.tokens import ALGORITHM
from app.db.models import Incident, OutboxEvent
from app.db.session import build_engine, build_sessionmaker
from app.main import app

pytestmark = pytest.mark.integration


def _token(settings: Settings, subject: uuid.UUID) -> str:
    now = datetime.now(tz=UTC)
    claims = {
        "sub": str(subject),
        "iat": now,
        "exp": now + timedelta(seconds=900),
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
    }
    return jwt.encode(claims, settings.jwt_secret, algorithm=ALGORITHM)


def _cleanup(incident_ids: list[uuid.UUID]) -> None:
    if not incident_ids:
        return

    async def run() -> None:
        engine = build_engine(Settings())
        factory = build_sessionmaker(engine)
        try:
            async with factory() as session:
                await session.execute(
                    delete(OutboxEvent).where(OutboxEvent.aggregate_id.in_(incident_ids))
                )
                await session.execute(delete(Incident).where(Incident.id.in_(incident_ids)))
                await session.commit()
        finally:
            await engine.dispose()

    asyncio.run(run())


def test_cancel_is_actor_scoped_and_allows_only_reported() -> None:
    settings = Settings()
    alice_id, bob_id = uuid.uuid4(), uuid.uuid4()
    created_ids: list[uuid.UUID] = []

    try:
        with TestClient(app) as client:
            alice_headers = {"Authorization": f"Bearer {_token(settings, alice_id)}"}
            bob_headers = {"Authorization": f"Bearer {_token(settings, bob_id)}"}

            created = client.post(
                "/v1/incidents",
                json={
                    "incident_type": "fire",
                    "description": "DEMO report that actor A will cancel",
                },
                headers=alice_headers,
            )
            assert created.status_code == 201
            incident = created.json()
            incident_id = uuid.UUID(incident["id"])
            created_ids.append(incident_id)
            assert incident["status"] == "reported"

            not_owned = client.post(
                f"/v1/incidents/{incident_id}/cancel",
                headers=bob_headers,
            )
            assert not_owned.status_code == 404
            assert not_owned.json() == {"detail": "incident not found"}

            cancelled = client.post(
                f"/v1/incidents/{incident_id}/cancel",
                headers=alice_headers,
            )
            assert cancelled.status_code == 200
            cancelled_body = cancelled.json()
            assert cancelled_body["id"] == str(incident_id)
            assert cancelled_body["reporter_identity_id"] == str(alice_id)
            assert cancelled_body["status"] == "cancelled"

            repeat = client.post(
                f"/v1/incidents/{incident_id}/cancel",
                headers=alice_headers,
            )
            assert repeat.status_code == 409
            assert repeat.json() == {
                "detail": "incident cannot be cancelled from its current status"
            }

            missing = client.post(
                f"/v1/incidents/{uuid.uuid4()}/cancel",
                headers=alice_headers,
            )
            assert missing.status_code == 404
            assert missing.json() == {"detail": "incident not found"}

            unauth = client.post(f"/v1/incidents/{incident_id}/cancel")
            assert unauth.status_code == 401
    finally:
        _cleanup(created_ids)
