"""Integration: incident intake stores and reads PostGIS geography points."""

from __future__ import annotations

import asyncio
import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, text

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


def test_postgis_location_round_trip_and_gist_index() -> None:
    settings = Settings()
    actor_id = uuid.uuid4()
    created_ids: list[uuid.UUID] = []

    try:
        with TestClient(app) as client:
            headers = {"Authorization": f"Bearer {_token(settings, actor_id)}"}

            with_point = client.post(
                "/v1/incidents",
                json={
                    "incident_type": "fire",
                    "description": "DEMO report near the station",
                    "latitude": 51.5074,
                    "longitude": -0.1278,
                },
                headers=headers,
            )
            assert with_point.status_code == 201
            point_body = with_point.json()
            created_ids.append(uuid.UUID(point_body["id"]))
            assert point_body["latitude"] == pytest.approx(51.5074)
            assert point_body["longitude"] == pytest.approx(-0.1278)

            detail = client.get(f"/v1/incidents/{point_body['id']}", headers=headers)
            assert detail.status_code == 200
            assert detail.json()["latitude"] == pytest.approx(51.5074)
            assert detail.json()["longitude"] == pytest.approx(-0.1278)

            listed = client.get("/v1/incidents", headers=headers)
            assert listed.status_code == 200
            assert len(listed.json()) == 1
            assert listed.json()[0]["latitude"] == pytest.approx(51.5074)

            without_point = client.post(
                "/v1/incidents",
                json={"incident_type": "other", "description": "DEMO report without location"},
                headers=headers,
            )
            assert without_point.status_code == 201
            created_ids.append(uuid.UUID(without_point.json()["id"]))
            assert without_point.json()["latitude"] is None
            assert without_point.json()["longitude"] is None

            half_point = client.post(
                "/v1/incidents",
                json={
                    "incident_type": "medical",
                    "description": "DEMO report with incomplete location",
                    "latitude": 51.5,
                },
                headers=headers,
            )
            assert half_point.status_code == 422

            async def check_db() -> None:
                engine = build_engine(settings)
                factory = build_sessionmaker(engine)
                try:
                    async with factory() as session:
                        index = await session.execute(
                            text(
                                "SELECT indexdef FROM pg_indexes "
                                "WHERE tablename = 'incidents' "
                                "AND indexname = 'ix_incidents_location'"
                            )
                        )
                        assert "using gist" in str(index.scalar_one()).lower()
                        distance = await session.execute(
                            text(
                                "SELECT ST_Distance("
                                "location, "
                                "ST_SetSRID(ST_MakePoint(-0.1278, 51.5074), 4326)::geography"
                                ") FROM incidents WHERE id = :incident_id"
                            ),
                            {"incident_id": created_ids[0]},
                        )
                        assert float(distance.scalar_one()) == pytest.approx(0.0, abs=1.0)
                finally:
                    await engine.dispose()

            asyncio.run(check_db())
    finally:
        _cleanup(created_ids)
