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
  OGD --> OD[Owner decision: JWT verified locally + audit row]
  OD --> RB
```
Identity and registry have separate databases and roles. No service imports
another service's code or reads another service's tables. Onboarding decisions
verify identity-issued tokens locally, without a runtime call to identity. See
ADR-0010, ADR-0011 and ADR-0012.
