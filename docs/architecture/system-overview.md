# System Overview

## Purpose
A simulated platform where citizens report emergencies,
approved organizations manage responders, and responders
receive assignments and share live location. It exists to
demonstrate distributed backend engineering, not to provide
real emergency services.

## Users
- **Citizen / guest:** reports an emergency and tracks it.
- **Responder:** accepts assignments and shares location.
- **Organization manager:** manages only their own responders.
- **Platform admin:** approves organizations and monitors everything.

## Out of scope
Payments, and any claim of integration with real agencies.
All data is simulated.

## Context diagram
```mermaid
flowchart LR
  C[Citizen or guest] --> P
  R[Responder] --> P
  O[Organization manager] --> P
  A[Platform admin] --> P
  P[Emergency Response Platform] --> M[Mailpit: dev email]
  P --> T[OpenStreetMap: map tiles]
```

## Service boundaries (DEMO)
```mermaid
flowchart LR
  I[Identity service] -->|writes identity.registered| IB[(identity DB: outbox)]
  IB --> OP[Identity outbox worker]
  OP -->|topic exchange identity.events| MQ[(RabbitMQ)]
  MQ -->|registry.identity-events| RC[Registry consumer]
  RC -->|upsert projection| RB[(registry DB: residents)]
  RB --> RA[Registry API: /v1/residents]
  RA --> OG[Owner creates organization]
  OG --> OGD[(registry DB: organizations)]
  OGD --> OD[Owner or manager decision: JWT verified locally + audit row]
  OD --> RB
  OGD --> MEM[(registry DB: members + invitations)]
  MEM --> OD
  MEM --> INV[Owner invites; invitee accepts with own token]
  INV --> MEM
  I -->|issues bearer token| INC
  INC[Incident API: JWT-verified intake/detail/cancel/events/triage] -->|owns| IDB[(incident DB: incidents + PostGIS location + status events)]
  IDB --> SCOPE[Actor-scoped list/detail/cancel/events by reporter_identity_id]
  INC --> DISP[Dispatcher queue/triage via DEMO allow-list]
```
Identity, registry and incident have separate databases and roles. No service
imports another service's code or reads another service's tables. Onboarding
decisions and incident intake both verify identity-issued tokens locally,
without a runtime call to identity. Roles are organization-scoped registry rows,
not JWT claims. Incident stores an opaque `reporter_identity_id` and never
queries identity or registry; reporter reads/cancel/events return 404 for missing or
not-owned rows. Reporter cancellation allows only `reported -> cancelled`; a DEMO
dispatcher allow-list (`INCIDENT_DISPATCHER_IDS`, no JWT role claim) can view the
queue and triage `reported -> triaged`. Status changes write the incident row, an
`incident_status_events` audit row, and an `outbox_events` row in the same DB
transaction under row locks. A separate incident-outbox worker publishes pending
events to durable RabbitMQ exchange `incident.events` with confirms and jittered
backoff (at-least-once; dedupe by `event_id`). Dispatch-service owns its own DB and
consumes `incident.events` into an idempotent projection/inbox (dedupe by `event_id`).
Intake accepts optional WGS84 coordinates stored as indexed PostGIS `geography(Point, 4326)`.
See ADR-0010 through ADR-0023.
