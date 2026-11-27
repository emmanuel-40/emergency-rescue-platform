"""Readiness semantics are tested without containers; live probes are a smoke check."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.readiness import DependencyReport, build_readiness
from app.main import app

client = TestClient(app)


def test_all_dependencies_ok() -> None:
    code, payload = build_readiness(
        [
            DependencyReport("postgres", True, True),
            DependencyReport("redis", True, False),
            DependencyReport("rabbitmq", True, True),
        ]
    )
    assert code == 200
    assert payload["status"] == "ready"


def test_critical_failure_forces_unavailable() -> None:
    code, payload = build_readiness(
        [
            DependencyReport("postgres", False, True, "OSError"),
            DependencyReport("redis", True, False),
            DependencyReport("rabbitmq", True, True),
        ]
    )
    assert code == 503
    assert payload["status"] == "unavailable"


def test_redis_failure_degrades_without_failing() -> None:
    """Redis is optional: identity still works, GPS/realtime will degrade."""
    code, payload = build_readiness(
        [
            DependencyReport("postgres", True, True),
            DependencyReport("redis", False, False, "ConnectionError"),
            DependencyReport("rabbitmq", True, True),
        ]
    )
    assert code == 200
    assert payload["status"] == "degraded"
    assert payload["dependencies"]["redis"]["ok"] is False


def test_endpoint_exposes_dependency_map(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_check(settings: Settings) -> list[DependencyReport]:
        return [
            DependencyReport("postgres", True, True),
            DependencyReport("redis", False, False, "ConnectionError"),
            DependencyReport("rabbitmq", True, True),
        ]

    monkeypatch.setattr("app.api.health.check_dependencies", fake_check)
    response = client.get("/health/ready")
    assert response.status_code == 200
    assert response.json()["status"] == "degraded"
