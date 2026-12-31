# ADR-0017: Actor-scoped incident cancellation transition

## Context

Step 16 adds the first incident state change after intake. Reporters need a way
to withdraw a DEMO report they created, but incident does not yet have
privileged triage/dispatch roles, broker events, or cross-service coordination.
The transition must preserve ownership and avoid leaking whether another actor's
incident exists.

## Options

1. Allow `POST /v1/incidents/{incident_id}/cancel` only for the owning reporter
   when the incident is `reported`; return 404 for missing/not-owned and 409 for
   invalid transitions.
   *Pro:* minimal, explicit state machine, no existence leak. *Con:* no admin or
   responder-driven cancellation yet.
2. Allow any authenticated caller to cancel any incident.
   *Pro:* simple. *Con:* breaks ownership and auditability.
3. Add privileged triage/resolve/cancel roles now.
   *Pro:* closer to operations. *Con:* premature; incident has no role model and
   would require cross-service authorization design.

## Decision

Option 1. The incident service exposes `POST /v1/incidents/{incident_id}/cancel`.
It verifies the identity JWT locally, looks up the row by both `id` and
`reporter_identity_id`, and locks the row before changing state. Missing or
not-owned rows return `404 incident not found`. Only `reported -> cancelled` is
allowed for the reporter; any other current status returns `409`.

## Consequences

- Reporters can withdraw only their own DEMO reports.
- The API makes invalid transitions explicit without exposing foreign rows.
- Future triage/resolve/privileged cancellation will require a separate
  authorization design and ADR; this step does not add broker publishing.
