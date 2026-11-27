"""Tracing skeleton: the request span carries the same id as the logs."""

from __future__ import annotations

from typing import cast

from fastapi.testclient import TestClient
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import SpanKind

from app.main import app

client = TestClient(app)


def test_request_span_carries_correlation_id() -> None:
    exporter = InMemorySpanExporter()
    provider = cast(TracerProvider, trace.get_tracer_provider())
    provider.add_span_processor(SimpleSpanProcessor(exporter))

    response = client.get("/health/live", headers={"X-Correlation-Id": "demo-trace-1"})

    assert response.status_code == 200
    assert response.headers["X-Correlation-ID"] == "demo-trace-1"
    correlated = [
        span
        for span in exporter.get_finished_spans()
        if span.kind == SpanKind.SERVER
        and span.attributes is not None
        and span.attributes.get("correlation_id") == "demo-trace-1"
    ]
    assert len(correlated) == 1
