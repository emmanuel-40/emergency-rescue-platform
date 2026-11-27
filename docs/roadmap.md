Foundation (compose, CI, logging, tracing skeleton)
  - [x] Identity service skeleton: health endpoints, typed config, JSON logs,
        correlation IDs (ADR-0001)
  - [x] Compose infrastructure (Postgres/PostGIS, Redis, RabbitMQ) — ADR-0002
  - [x] Real readiness checks and graceful Redis degradation — ADR-0003
  - [x] CI (Ruff, mypy, pytest) and tracing skeleton — ADR-0004
Identity
Outbox and events
Registry and onboarding
Incident
Location/PostGIS
Dispatch
Realtime
Frontend (built incrementally alongside 4–8)
Hardening (load, profiling, failure tests)
Kubernetes
Docs polish