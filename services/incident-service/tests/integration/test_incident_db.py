"""DB-backed checks for the incident-owned schema and readiness probe."""

from __future__ import annotations

import asyncio
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select, text

from app.core.config import get_settings
from app.db.models import Incident
from app.db.session import build_engine, build_sessionmaker
from app.main import create_app

pytestmark = pytest.mark.integration


def test_incident_schema_is_migrated_and_owns_rows() -> None:
    settings = get_settings()

    async def scenario() -> None:
        engine = build_engine(settings)
        factory = build_sessionmaker(engine)
        try:
            async with factory() as session:
                try:
                    version: str = (
                        await session.execute(
                            text("SELECT version_num FROM alembic_version")
                        )
                    ).scalar_one()
                    assert version == "0004"

                    outbox_table: str | None = (
                        await session.execute(text("SELECT to_regclass('public.outbox_events')"))
                    ).scalar_one()
                    assert outbox_table == "outbox_events"

                    reporter_id = uuid.uuid4()
                    incident_id = uuid.uuid4()
                    await session.execute(
                        text(
                            "INSERT INTO incidents "
                            "(id, reporter_identity_id, incident_type, description) "
                            "VALUES (:id, :reporter_id, :incident_type, :description)"
                        ),
                        {
                            "id": incident_id,
                            "reporter_id": reporter_id,
                            "incident_type": "fire",
                            "description": "DEMO smoke incident",
                        },
                    )
                    await session.commit()

                    row = (
                        await session.execute(
                            select(Incident).where(Incident.id == incident_id)
                        )
                    ).scalar_one()
                    assert row.reporter_identity_id == reporter_id
                    assert row.status == "reported"
                finally:
                    await session.execute(delete(Incident))
                    await session.commit()
        finally:
            await engine.dispose()

    asyncio.run(scenario())


def test_ready_uses_real_incident_database() -> None:
    with TestClient(create_app()) as client:
        response = client.get("/health/ready")
    assert response.status_code == 200
    assert response.json()["dependencies"]["postgres"]["ok"] is True
