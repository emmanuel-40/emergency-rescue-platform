Foundation (compose, CI, logging, tracing skeleton)

  - [x] Identity service skeleton: health endpoints, typed config, JSON logs,

        correlation IDs (ADR-0001)

  - [x] Compose infrastructure (Postgres/PostGIS, Redis, RabbitMQ) — ADR-0002

  - [x] Real readiness checks and graceful Redis degradation — ADR-0003

  - [x] CI (Ruff, mypy, pytest) and tracing skeleton — ADR-0004

Identity

  - [x] SQLAlchemy 2 async engine and first Alembic migration — ADR-0005

  - [x] Registration endpoint and Argon2id password hashing — ADR-0006

  - [x] Login and short-lived access tokens — ADR-0007

Outbox and events

  - [x] Outbox table and transactional event insertion — ADR-0008

  - [x] RabbitMQ publisher worker with retries and backoff — ADR-0009

Registry and onboarding

  - [x] Registry service boundary with its own DB role — ADR-0010

  - [x] Idempotent identity.registered projection — ADR-0011

  - [x] Owner-driven onboarding transitions with audit trail — ADR-0012

  - [x] Organization invitations and manager roles — ADR-0013

Incident

  - [x] Incident service boundary with its own DB role — ADR-0014

  - [x] Authenticated, actor-scoped incident intake — ADR-0015

  - [x] Actor-scoped incident detail read — ADR-0016

  - [x] Actor-scoped incident cancellation transition — ADR-0017

  - [x] Incident status audit trail (same-tx, actor-scoped) — ADR-0019

  - [x] Dispatcher triage queue + reported->triaged transition  ADR-0020

  - [x] Incident transactional outbox (state+audit+event, no publisher) - ADR-0021
  - [x] Incident outbox publisher worker (RabbitMQ, jittered backoff) - ADR-0022
  - [x] Incident resolve transition (dispatcher, audited + outbox)
  - [x] Dispatch projection service consumes incident.events (idempotent inbox) - ADR-0023

Location/PostGIS

  - [x] PostGIS geography location on incident intake — ADR-0018

Dispatch

Realtime

Frontend (built incrementally alongside 4–8)

Hardening (load, profiling, failure tests)

Kubernetes

Docs polish