"""Integration: authenticated intake stores only the token actor's incidents."""

from __future__ import annotations

import asyncio
import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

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


def test_intake_is_authenticated_and_actor_scoped() -> None:
    settings = Settings()
    alice_id, bob_id = uuid.uuid4(), uuid.uuid4()
    created_ids: list[uuid.UUID] = []

    try:
        with TestClient(app) as client:
            alice_headers = {"Authorization": f"Bearer {_token(settings, alice_id)}"}
            bob_headers = {"Authorization": f"Bearer {_token(settings, bob_id)}"}

            assert client.post("/v1/incidents", json={}).status_code == 401
            assert (
                client.post(
                    "/v1/incidents",
                    json={},
                    headers={"Authorization": "Bearer not-a-token"},
                ).status_code
                == 401
            )
            assert client.get("/v1/incidents").status_code == 401

            invalid = client.post(
                "/v1/incidents",
                json={"incident_type": "volcano", "description": "DEMO smoke incident"},
                headers=alice_headers,
            )
            assert invalid.status_code == 422

            alice_response = client.post(
                "/v1/incidents",
                json={
                    "incident_type": "fire",
                    "description": "DEMO fire reported by actor A",
                },
                headers=alice_headers,
            )
            assert alice_response.status_code == 201
            alice = alice_response.json()
            alice_id_value = uuid.UUID(alice["id"])
            created_ids.append(alice_id_value)
            assert alice["reporter_identity_id"] == str(alice_id)
            assert alice["status"] == "reported"

            bob_response = client.post(
                "/v1/incidents",
                json={
                    "incident_type": "medical",
                    "description": "DEMO medical call reported by actor B",
                },
                headers=bob_headers,
            )
            assert bob_response.status_code == 201
            bob = bob_response.json()
            bob_id_value = uuid.UUID(bob["id"])
            created_ids.append(bob_id_value)
            assert bob["reporter_identity_id"] == str(bob_id)

            alice_list = client.get("/v1/incidents", headers=alice_headers)
            assert alice_list.status_code == 200
            alice_ids = {row["id"] for row in alice_list.json()}
            assert alice_ids == {str(alice_id_value)}

            bob_list = client.get("/v1/incidents", headers=bob_headers)
            assert bob_list.status_code == 200
            bob_ids = {row["id"] for row in bob_list.json()}
            assert bob_ids == {str(bob_id_value)}

            async def verify_ownership() -> None:
                engine = build_engine(settings)
                factory = build_sessionmaker(engine)
                try:
                    async with factory() as session:
                        row = (
                            await session.execute(
                                select(Incident).where(Incident.id == alice_id_value)
                            )
                        ).scalar_one()
                        assert row.reporter_identity_id == alice_id
                        assert row.incident_type == "fire"
                finally:
                    await engine.dispose()

            asyncio.run(verify_ownership())
    finally:
        _cleanup(created_ids)
