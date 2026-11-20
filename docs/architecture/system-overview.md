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
