# ADR-0015: Authenticated incident intake

## Context

The incident service owns an `incidents` table but cannot yet accept reports.
Identity already issues short-lived HS256 bearer tokens whose `sub` claim is the
identity UUID, with the fixed issuer and audience from ADR-0007. Registry treats
that token as a wire contract and verifies it locally rather than calling
identity at runtime (ADR-0012). Incident intake must know who reported a row and
must not leak one reporter's rows to another actor. It does not yet need
organization roles, location, dispatch or broker integration.

## Options

1. Call `GET /v1/identities/me` on every incident request.
   *Pro:* identity remains the only verifier. *Con:* runtime coupling, extra hop,
   and identity becomes a hard dependency for incident availability.
2. Trust a client-supplied identity id header.
   *Pro:* trivial. *Con:* anyone could impersonate any reporter.
3. Locally verify identity's JWT with the same DEMO secret, issuer, audience and
   required claims, then derive the actor UUID from `sub`.
   *Pro:* no runtime call, no shared code import, and a signed actor id. *Con:*
   the symmetric DEMO key must be configured consistently in both services.
4. Ask registry for the reporter's organization role before accepting a report.
   *Pro:* enables role-based intake later. *Con:* couples incident to registry
   for a boundary step that only needs an authenticated reporter.

## Decision

Option 3. Incident duplicates a small verifier in `app/core/tokens.py`; it does
not import identity or registry code. `POST /v1/incidents` requires a valid
Bearer token and accepts an allow-listed `incident_type` plus a bounded
`description` (`fire`, `medical`, `collision`, `other`). The row stores the
verified `sub` as opaque `reporter_identity_id` with status `reported`; there is
no foreign key and no identity query. `GET /v1/incidents` returns only rows for
that same actor, newest first, with bounded `limit`/`offset`. Missing, malformed,
expired or wrongly signed tokens return a generic 401 with
`WWW-Authenticate: Bearer`. The baseline `0001` table already fits this data, so
no new migration is needed.

## Consequences

- Incident can accept reports while identity is unavailable, because token
  verification is local; it still depends on its own Postgres database.
- No actor can list another actor's reports through this endpoint, but any valid
  identity token may file one; abuse controls and rate limiting are later work.
- Roles remain registry-owned and are not copied into JWT claims or incident
  rows. Organization-scoped dispatch authorization can be added separately.
- The shared symmetric secret is a **DEMO limitation**. A production design
  should use asymmetric signing keys or JWKS and a documented key rotation path.
- Location, triage state transitions, notifications and broker publishing are
  intentionally out of scope for this step.
