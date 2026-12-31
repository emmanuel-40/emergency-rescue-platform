# ADR-0020: Dispatcher triage (DEMO allow-list)

## Context

Incident intake/cancel were reporter-scoped only. The next realistic step is a
dispatcher view and a controlled `reported -> triaged` transition, but the
platform does not yet have a role model in the JWT or a runtime identity/registry
authorization call from incident.

## Options

1. Add role claims to JWT and enforce roles in incident.
   *Pro:* general. *Con:* expands identity contract and token scope now.
2. Configure a DEMO allow-list of dispatcher identity `sub` IDs in incident.
   *Pro:* no token/contract change, no cross-service call, explicit and testable.
   *Con:* static config; not a production role system.
3. Let any authenticated actor triage.
   *Pro:* trivial. *Con:* no authorization boundary.

## Decision

Option 2. Incident reads `INCIDENT_DISPATCHER_IDS` (comma-separated UUIDs) as a
configured DEMO allow-list. Dispatcher endpoints require a verified JWT whose
`sub` is in that set (`403` otherwise). `GET /v1/incidents/dispatch/queue`
lists incidents for dispatchers. `POST /v1/incidents/{incident_id}/triage`
locks the row (`FOR UPDATE`), allows only `reported -> triaged`, writes an
`incident_status_events` audit row in the same transaction, and returns `409`
for invalid transitions / `404` for missing IDs.

## Consequences

- Adds a minimal authorization boundary without cross-service coupling.
- Reuses the Step 18 audit trail; no new table/migration.
- Static allow-list is DEMO-only; real role/assignment comes later (registry/JWT
  claims or a dedicated authorization service).
