# ADR-0001: Service skeleton, configuration and observability baseline

Status: Accepted

## Context
The repository contains documentation only. Before any business code is
written, every service needs a bootable HTTP process, typed configuration,
and logs that can be tied to a single request. The platform will later span
several FastAPI services, RabbitMQ consumers and an outbox relay, so a
request id must travel with the work across process boundaries.

## Options considered
1. Print plain text with the standard logger and parse it later.
2. Use a third-party logging platform SDK.
3. Use the standard `logging` module with a JSON formatter and a
   `ContextVar` holding a correlation id, accepting it from an inbound
   header and echoing it on the response.

Option 1 makes cross-service debugging manual. Option 2 adds a paid or
self-hosted dependency before it is needed and conflicts with the constraint
of no paid services. Option 3 is stdlib-only and portable to Compose and
Kubernetes unchanged.

## Decision
Adopt option 3. Configuration comes from `IDENTITY_`-prefixed environment
variables through `pydantic-settings`, cached for the process lifetime.
`/health/live` checks only the process; `/health/ready` is an explicit stub
that will gain real dependency checks when infrastructure is introduced.
The service is run with `python -m app` so uvicorn does not replace our
JSON formatter. The caller-supplied correlation id is limited to 64
characters to prevent log flooding.

## Consequences and trade-offs
- Every log line is machine-readable now, so later Grafana queries need no
  rework.
- Readiness currently reports success without checking anything. This is
  documented and tested as a stub; it must not be treated as production
  readiness.
- The correlation id is not yet propagated into RabbitMQ envelopes or
  OpenTelemetry spans. That is a later step, not an omission hidden here.
- The context is per-process; a future worker consuming a RabbitMQ message
  must seed it from the event envelope explicitly.
