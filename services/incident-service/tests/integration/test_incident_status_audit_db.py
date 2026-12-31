"""Integration: incident status changes are audit-trailed in the same transaction."""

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
from app.db.models import Incident, IncidentStatusEvent, OutboxEvent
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
                await session.execute(
                    delete(IncidentStatusEvent).where(
                        IncidentStatusEvent.incident_id.in_(incident_ids)
                    )
                )
                await session.execute(delete(Incident).where(Incident.id.in_(incident_ids)))
                await session.commit()
        finally:
            await engine.dispose()

    asyncio.run(run())


def _count_events(incident_id: uuid.UUID) -> int:
    async def run() -> int:
        engine = build_engine(Settings())
        factory = build_sessionmaker(engine)
        try:
            async with factory() as session:
                rows = (
                    await session.execute(
                        select(IncidentStatusEvent).where(
                            IncidentStatusEvent.incident_id == incident_id
                        )
                    )
                ).scalars().all()
                return len(rows)
        finally:
            await engine.dispose()

    return asyncio.run(run())


def _outbox_rows(incident_id: uuid.UUID) -> list[tuple[str, dict[str, str]]]:
    async def run() -> list[tuple[str, dict[str, str]]]:
        engine = build_engine(Settings())
        factory = build_sessionmaker(engine)
        try:
            async with factory() as session:
                rows = (
                    await session.execute(
                        select(OutboxEvent.event_type, OutboxEvent.payload)
                        .where(OutboxEvent.aggregate_id == incident_id)
                        .order_by(OutboxEvent.occurred_at.asc(), OutboxEvent.id.asc())
                    )
                ).all()
                return [(r[0], dict(r[1])) for r in rows]
        finally:
            await engine.dispose()

    return asyncio.run(run())


def test_status_events_are_recorded_and_actor_scoped() -> None:
    settings = Settings()
    alice_id, bob_id = uuid.uuid4(), uuid.uuid4()
    created_ids: list[uuid.UUID] = []

    try:
        with TestClient(app) as client:
            alice = {"Authorization": f"Bearer {_token(settings, alice_id)}"}
            bob = {"Authorization": f"Bearer {_token(settings, bob_id)}"}

            created = client.post(
                "/v1/incidents",
                json={"incident_type": "fire", "description": "DEMO audit trail report"},
                headers=alice,
            )
            assert created.status_code == 201
            incident_id = uuid.UUID(created.json()["id"])
            created_ids.append(incident_id)

            events = client.get(f"/v1/incidents/{incident_id}/events", headers=alice)
            assert events.status_code == 200
            body = events.json()
            assert len(body) == 1
            assert body[0]["incident_id"] == str(incident_id)
            assert body[0]["actor_identity_id"] == str(alice_id)
            assert body[0]["from_status"] is None
            assert body[0]["to_status"] == "reported"

            cancelled = client.post(f"/v1/incidents/{incident_id}/cancel", headers=alice)
            assert cancelled.status_code == 200

            events_after = client.get(f"/v1/incidents/{incident_id}/events", headers=alice)
            assert events_after.status_code == 200
            after = events_after.json()
            assert len(after) == 2
            assert [e["to_status"] for e in after] == ["reported", "cancelled"]
            assert after[1]["from_status"] == "reported"
            assert after[1]["actor_identity_id"] == str(alice_id)

            outbox = _outbox_rows(incident_id)
            assert [row[0] for row in outbox] == ["incident.reported", "incident.cancelled"]
            assert outbox[0][1] == {
                "incident_id": str(incident_id),
                "actor_identity_id": str(alice_id),
                "status": "reported",
            }
            assert outbox[1][1]["status"] == "cancelled"

            repeat = client.post(f"/v1/incidents/{incident_id}/cancel", headers=alice)
            assert repeat.status_code == 409
            assert _count_events(incident_id) == 2
            assert len(_outbox_rows(incident_id)) == 2

            not_owned = client.get(f"/v1/incidents/{incident_id}/events", headers=bob)
            assert not_owned.status_code == 404
            assert not_owned.json() == {"detail": "incident not found"}

            missing = client.get(f"/v1/incidents/{uuid.uuid4()}/events", headers=alice)
            assert missing.status_code == 404

            unauth = client.get(f"/v1/incidents/{incident_id}/events")
            assert unauth.status_code == 401
    finally:
        _cleanup(created_ids)
