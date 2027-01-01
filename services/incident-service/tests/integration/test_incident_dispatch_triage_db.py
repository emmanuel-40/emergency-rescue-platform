"""Integration: dispatcher can triage reported incidents; reporters cannot."""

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
                    delete(IncidentStatusEvent).where(IncidentStatusEvent.incident_id.in_(incident_ids))
                )
                await session.execute(delete(Incident).where(Incident.id.in_(incident_ids)))
                await session.commit()
        finally:
            await engine.dispose()

    asyncio.run(run())




def _outbox_types(incident_id: uuid.UUID) -> list[str]:
    async def run() -> list[str]:
        engine = build_engine(Settings())
        factory = build_sessionmaker(engine)
        try:
            async with factory() as session:
                rows = (
                    await session.execute(
                        select(OutboxEvent.event_type)
                        .where(OutboxEvent.aggregate_id == incident_id)
                        .order_by(OutboxEvent.occurred_at.asc(), OutboxEvent.id.asc())
                    )
                ).scalars().all()
                return list(rows)
        finally:
            await engine.dispose()

    return asyncio.run(run())
def _event_statuses(incident_id: uuid.UUID) -> list[tuple[str | None, str]]:
    async def run() -> list[tuple[str | None, str]]:
        engine = build_engine(Settings())
        factory = build_sessionmaker(engine)
        try:
            async with factory() as session:
                rows = (
                    await session.execute(
                        select(IncidentStatusEvent.from_status, IncidentStatusEvent.to_status)
                        .where(IncidentStatusEvent.incident_id == incident_id)
                        .order_by(
                            IncidentStatusEvent.created_at.asc(),
                            IncidentStatusEvent.id.asc(),
                        )
                    )
                ).all()
                return [(r[0], r[1]) for r in rows]
        finally:
            await engine.dispose()

    return asyncio.run(run())


def test_dispatcher_can_triage_and_queue(monkeypatch: pytest.MonkeyPatch) -> None:
    dispatcher_id, reporter_id = uuid.uuid4(), uuid.uuid4()
    monkeypatch.setenv("INCIDENT_DISPATCHER_IDS", str(dispatcher_id))
    from app.core.config import get_settings

    get_settings.cache_clear()
    settings = Settings()
    created_ids: list[uuid.UUID] = []

    try:
        with TestClient(app) as client:
            dispatcher = {"Authorization": f"Bearer {_token(settings, dispatcher_id)}"}
            reporter = {"Authorization": f"Bearer {_token(settings, reporter_id)}"}

            created = client.post(
                "/v1/incidents",
                json={"incident_type": "medical", "description": "DEMO triage candidate report"},
                headers=reporter,
            )
            assert created.status_code == 201
            incident_id = uuid.UUID(created.json()["id"])
            created_ids.append(incident_id)

            forbidden = client.get("/v1/incidents/dispatch/queue", headers=reporter)
            assert forbidden.status_code == 403
            assert forbidden.json() == {"detail": "dispatcher access required"}

            queue = client.get("/v1/incidents/dispatch/queue", headers=dispatcher)
            assert queue.status_code == 200
            assert any(row["id"] == str(incident_id) for row in queue.json())

            triaged = client.post(f"/v1/incidents/{incident_id}/triage", headers=dispatcher)
            assert triaged.status_code == 200
            body = triaged.json()
            assert body["status"] == "triaged"
            assert body["id"] == str(incident_id)

            assert _event_statuses(incident_id) == [(None, "reported"), ("reported", "triaged")]
            assert _outbox_types(incident_id) == ["incident.reported", "incident.triaged"]

            repeat = client.post(f"/v1/incidents/{incident_id}/triage", headers=dispatcher)
            assert repeat.status_code == 409

            resolved = client.post(f"/v1/incidents/{incident_id}/resolve", headers=dispatcher)
            assert resolved.status_code == 200
            assert resolved.json()["status"] == "resolved"

            assert _event_statuses(incident_id) == [
                (None, "reported"),
                ("reported", "triaged"),
                ("triaged", "resolved"),
            ]
            assert _outbox_types(incident_id) == [
                "incident.reported",
                "incident.triaged",
                "incident.resolved",
            ]

            resolve_again = client.post(f"/v1/incidents/{incident_id}/resolve", headers=dispatcher)
            assert resolve_again.status_code == 409

            reporter_cancel = client.post(f"/v1/incidents/{incident_id}/cancel", headers=reporter)
            assert reporter_cancel.status_code == 409

            reporter_triage = client.post(f"/v1/incidents/{incident_id}/triage", headers=reporter)
            assert reporter_triage.status_code == 403

            missing = client.post(f"/v1/incidents/{uuid.uuid4()}/triage", headers=dispatcher)
            assert missing.status_code == 404

            unauth = client.post(f"/v1/incidents/{incident_id}/triage")
            assert unauth.status_code == 401
    finally:
        get_settings.cache_clear()
        _cleanup(created_ids)
