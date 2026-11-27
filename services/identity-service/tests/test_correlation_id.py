"""Correlation ids must survive the HTTP boundary unchanged or be generated."""

from __future__ import annotations

import json
import logging
import uuid

from fastapi.testclient import TestClient

from app.core.logging import CORRELATION_ID, JsonFormatter
from app.main import app

client = TestClient(app)


def test_echoes_a_valid_caller_id() -> None:
    response = client.get("/health/live", headers={"X-Correlation-ID": "demo-123"})
    assert response.status_code == 200
    assert response.headers["X-Correlation-ID"] == "demo-123"


def test_generates_an_id_when_none_is_supplied() -> None:
    response = client.get("/health/live")
    supplied = response.headers["X-Correlation-ID"]
    assert uuid.UUID(supplied)


def test_does_not_echo_an_oversized_id() -> None:
    """A caller cannot push unbounded text into our logs."""
    response = client.get("/health/live", headers={"X-Correlation-ID": "x" * 200})
    supplied = response.headers["X-Correlation-ID"]
    assert len(supplied) == 36
    assert uuid.UUID(supplied)


def test_formatter_puts_correlation_id_and_extras_in_json() -> None:
    """Access logs must be queryable by id and by status code later in Grafana."""
    token = CORRELATION_ID.set("fmt-42")
    try:
        record = logging.LogRecord(
            "identity.access", logging.INFO, __file__, 1, "request completed", (), None
        )
        record.__dict__["status_code"] = 200
        payload = json.loads(JsonFormatter().format(record))
    finally:
        CORRELATION_ID.reset(token)
    assert payload["correlation_id"] == "fmt-42"
    assert payload["status_code"] == 200
