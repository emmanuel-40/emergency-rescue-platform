# ADR-0019: Incident status audit trail

## Context

Incident status changes (create/reported, reporter cancellation) were persisted
only as the current `incidents.status` value. That made it impossible to prove
when and by whom a transition happened, and a future dispatch/ops workflow would
need a trustworthy timeline. The audit must not leak cross-actor incident
existence and must not depend on identity/registry services.

## Options

1. Keep only current status on `incidents`.
   *Pro:* simplest. *Con:* no history, weak auditability.
2. Append an `incident_status_events` row in the same DB transaction as the
   incident insert/update; expose events only to the owning actor.
   *Pro:* atomic state+audit, append-only history, ownership enforced.
   *Con:* one extra table/write per transition.
3. Publish status events to a broker only.
   *Pro:* decoupled consumers. *Con:* no local source of truth/query path yet.

## Decision

Option 2. Incident owns an append-only `incident_status_events` table
(`incident_id`, `actor_identity_id`, `from_status`, `to_status`, `created_at`).
Create records `null -> reported`; reporter cancel records
`reported -> cancelled` in the same transaction as the row lock/update. Failed
transitions write nothing. `GET /v1/incidents/{incident_id}/events` returns the
timeline only for the owning actor; missing/not-owned returns `404`.

## Consequences

- Every persisted transition has an actor and timestamp.
- Audit rows cannot diverge from the stored status change.
- Future privileged/dispatch transitions can reuse the same table with explicit
  authorization rules (separate ADR).
