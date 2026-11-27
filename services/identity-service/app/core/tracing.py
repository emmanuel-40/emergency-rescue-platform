"""Minimal OpenTelemetry tracing for the identity service.

FastAPI creates a server span for each request once an SDK is installed. Our
job is to configure the exporter and attach the request's correlation id to
that span, so a log line and a trace can be joined. Spans print to stdout for
the local demo; the OTLP collector arrives later with no application changes.
See ADR-0004.
"""

from __future__ import annotations

from opentelemetry import trace
from opentelemetry.sdk.resources import SERVICE_NAME, Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import (
    ConsoleSpanExporter,
    SimpleSpanProcessor,
    SpanExporter,
)

from app.core.config import Settings


def setup_tracing(
    settings: Settings, exporter: SpanExporter | None = None
) -> TracerProvider:
    """Install the process-wide provider once and return it.

    SimpleSpanProcessor is deliberate: a demo benefits from seeing spans
    immediately, and there is no background thread to shut down.
    """
    provider = TracerProvider(
        resource=Resource.create({SERVICE_NAME: settings.service_name})
    )
    chosen = exporter if exporter is not None else ConsoleSpanExporter()
    provider.add_span_processor(SimpleSpanProcessor(chosen))
    trace.set_tracer_provider(provider)
    return provider


def attach_correlation_id(correlation_id: str) -> None:
    """Put the same id as the JSON logs onto the active request span."""
    trace.get_current_span().set_attribute("correlation_id", correlation_id)
