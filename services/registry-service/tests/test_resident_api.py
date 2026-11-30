"""Offline checks for the read model and liveness endpoint."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from fastapi.testclient import TestClient

from app.main import app
from app.schemas.resident import ResidentRead

client = TestClient(app)


def test_live_does_not_touch_dependencies() -> None:
    response = client.get("/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "alive"}


def test_read_model_exposes_no_credentials() -> None:
    resident = ResidentRead(
        identity_id=uuid.uuid4(),
        role="citizen",
        onboarding_status="pending",
        observed_at=datetime.now(tz=UTC),
    )
    payload = resident.model_dump(mode="json")
    assert set(payload) == {
        "identity_id",
        "role",
        "onboarding_status",
        "observed_at",
        "organization_id",
        "onboarding_decided_at",
    }
    assert payload["organization_id"] is None
    assert payload["onboarding_decided_at"] is None
