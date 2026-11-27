# ADR-0003: Readiness semantics and graceful Redis degradation

Status: Accepted

## Context
ADR-0001 shipped `/health/ready` as an explicit stub because no dependencies
existed yet. ADR-0002 added real Postgres/PostGIS, Redis and RabbitMQ
containers, so the stub is now misleading: it reports `ready` even when every
dependency is down. Orchestrators (Kubernetes later) need a truthful signal to
decide whether to send traffic to a pod. The three dependencies are not equally
important: identity data lives in Postgres, domain events need RabbitMQ, while
Redis will hold only ephemeral GPS positions and pub/sub fan-out.

## Options considered
1. Keep the stub and let the first real request fail with a connection error.
2. Probe all dependencies and return 503 if any one of them fails.
3. Probe all dependencies concurrently, classify critical vs optional, return
   503 only for critical failures, and 200 with `degraded` for optional ones.

Option 1 hides failures until a user requests something, which is bad for a
dispatch demo. Option 2 would take the whole identity service down when Redis
restarts, even though identity requests do not need Redis at all. Option 3
matches the actual dependency contract and keeps the laptop demo resilient.

## Decision
Adopt option 3. `check_dependencies` opens short-lived connections to Postgres
(`SELECT 1`), Redis (`PING`) and RabbitMQ (AMQP connect) concurrently, each with
a bounded timeout from `IDENTITY_READINESS_TIMEOUT_SECONDS` (default 2s).
Postgres and RabbitMQ are critical; Redis is optional. `build_readiness` maps
critical failures to HTTP 503 with status `unavailable`, optional-only failures
to 200 with status `degraded`, and all-healthy to 200 with `ready`. The response
always includes a per-dependency map with `ok`, `critical` and an `error` that
contains only the exception class name — never a URL with demo credentials.
`/health/live` remains dependency-free.

## Consequences
- Readiness now performs real network I/O, so it must never be used as a
  liveness probe; `/health/live` stays cheap and local.
- Every probe has a timeout, so one hung dependency cannot hang the endpoint.
- Redis can be stopped during the demo and identity still serves requests;
  GPS caching/realtime will degrade until it returns. This is intentional.
- Credentials stay out of logs and HTTP responses by construction.
- Tests cover the three status combinations without needing containers; the
  live probes are verified separately with `docker compose` smoke checks.
- When SQLAlchemy and the outbox arrive, the same probe functions will be
  reused with the real pool/publisher rather than rewritten.
