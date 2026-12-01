"""Health endpoints stay stable for Compose probes."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.api import health
from app.core.config import Settings
from app.core.readiness import DependencyReport
from app.main import create_app


def test_live_has_no_dependency_probe() -> None:
    with TestClient(create_app()) as client:
        response = client.get("/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "alive"}
    assert response.headers["X-Correlation-ID"]


def test_ready_reports_only_postgres(monkeypatch: pytest.MonkeyPatch) -> None:
    async def reports(settings: Settings) -> list[DependencyReport]:
        return [DependencyReport(name="postgres", ok=True, critical=True)]

    monkeypatch.setattr(health, "check_dependencies", reports)
    with TestClient(create_app()) as client:
        response = client.get("/health/ready")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "dependencies": {
            "postgres": {"ok": True, "critical": True, "error": None}
        },
    }


def test_ready_returns_503_when_postgres_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def reports(settings: Settings) -> list[DependencyReport]:
        return [
            DependencyReport(
                name="postgres", ok=False, critical=True, error="TimeoutError"
            )
        ]

    monkeypatch.setattr(health, "check_dependencies", reports)
    with TestClient(create_app()) as client:
        response = client.get("/health/ready")
    assert response.status_code == 503
    assert response.json()["status"] == "unavailable"
