"""Integration: incident detail is actor-scoped and hides missing/not-owned IDs."""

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


def test_get_incident_is_actor_scoped_and_hides_missing_rows() -> None:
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
                    "incident_type": "collision",
                    "description": "DEMO collision reported by actor A",
                },
                headers=alice_headers,
            )
            assert created.status_code == 201
            incident = created.json()
            incident_id = uuid.UUID(incident["id"])
            created_ids.append(incident_id)

            own = client.get(f"/v1/incidents/{incident_id}", headers=alice_headers)
            assert own.status_code == 200
            body = own.json()
            assert body["id"] == str(incident_id)
            assert body["reporter_identity_id"] == str(alice_id)
            assert body["status"] == "reported"

            not_owned = client.get(f"/v1/incidents/{incident_id}", headers=bob_headers)
            assert not_owned.status_code == 404
            assert not_owned.json() == {"detail": "incident not found"}

            missing = client.get(f"/v1/incidents/{uuid.uuid4()}", headers=alice_headers)
            assert missing.status_code == 404
            assert missing.json() == {"detail": "incident not found"}

            unauth = client.get(f"/v1/incidents/{incident_id}")
            assert unauth.status_code == 401
    finally:
        _cleanup(created_ids)
