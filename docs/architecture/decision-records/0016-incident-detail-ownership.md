# ADR-0016: Incident detail ownership and not-found response

## Context

Step 14 added authenticated, actor-scoped incident intake and list endpoints.
Reporters also need to fetch one report by id, but incident rows are owned by an
opaque `reporter_identity_id` derived from the verified identity JWT. The detail
endpoint must not let one authenticated actor discover whether another actor's
incident exists.

## Options

1. Return the incident when the id exists and belongs to the actor; return 403
   when it exists but belongs to someone else.
   *Pro:* explicit denial. *Con:* leaks that the id exists.
2. Return the incident only when both `id` and `reporter_identity_id` match the
   actor; return 404 for both missing and not-owned rows.
   *Pro:* avoids existence leakage and keeps the query simple. *Con:* callers
   cannot distinguish "missing" from "forbidden".
3. Add a registry/identity role check for cross-actor reads.
   *Pro:* future admin workflows. *Con:* premature coupling and no role model in
   incident yet.

## Decision

Option 2. `GET /v1/incidents/{incident_id}` requires a valid Bearer token and
queries by both `id` and the verified actor id. If no row matches, the service
returns `404 incident not found`. The service does not call identity or registry
and does not expose a separate authorization-failure signal for foreign rows.

## Consequences

- Reporters can retrieve only their own DEMO incidents.
- Missing and not-owned ids look the same to clients, which reduces information
  disclosure.
- Future privileged cross-actor reads will need an explicit authorization design
  (and likely an ADR) rather than silently weakening this rule.
