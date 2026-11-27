# ADR-0004: CI enforcement and OpenTelemetry tracing skeleton

Status: Accepted

## Context
Steps 1–3 were verified by running Ruff, mypy and pytest manually on one
laptop. Nothing prevents a future PR from merging with a lint error, an untyped
function or a failing test. ADR-0001 gave each log line a `correlation_id`, but
once requests cross services a log line alone cannot show the full path of a
request. The platform stack calls for OpenTelemetry, yet there is no collector
and no paid observability service — the demo must run offline.

## Options considered
1. Keep verification manual and rely on logs only.
2. Add one GitHub Actions workflow that runs the exact local commands, and add
   a minimal OpenTelemetry SDK provider with console export that attaches the
   correlation id to FastAPI's native request spans.
3. Add a full CI matrix plus an OTLP collector, Prometheus and Grafana now.

Option 1 makes regressions easy to merge and leaves cross-service requests
untraceable. Option 3 requires containers and dashboards before there are
enough services or events to make them useful, and it would slow every PR.
Option 2 enforces the existing contract and establishes trace context early.

## Decision
Adopt option 2.

CI: `.github/workflows/ci.yml` runs on pushes to `main` and on every pull
request. It uses Python 3.12 with pip caching, least-privilege permissions and
cancellation of superseded runs. The three steps are exactly `ruff check .`,
`mypy app tests` and `pytest` from `services/identity-service`, so local and CI
results cannot drift. The dev dependency moves from `httpx` to `httpx2` to
remove Starlette's deprecation warning from every CI log.

Tracing: `app/core/tracing.py` installs one global `TracerProvider` at startup
with a `ConsoleSpanExporter` and a `SimpleSpanProcessor`. FastAPI already emits
a server span per request once an SDK is present, so we do not create a second
span: the correlation middleware attaches the request id to the active span
instead. Tests add an `InMemorySpanExporter` to the same provider rather than
reading stdout. OTLP export, instrumentation of outbound calls, collectors and
dashboards are deferred to the observability step; they replace the exporter,
not the application code.

## Consequences
- A failing lint, type check or test blocks a PR; branch protection should be
  enabled once the repository has more contributors.
- CI runs no containers: unit tests must stay dependency-free, which is why
  readiness semantics are tested with injected reports and live probes are
  smoke-checked separately.
- Spans appear on stdout locally, so a single request produces both a JSON log
  line and a FastAPI server span carrying the same correlation id.
- `trace.set_tracer_provider` is called once at import; tests add a processor
  to that provider rather than replacing it.
- No tracing backend exists yet, so this is a foundation, not observability.
