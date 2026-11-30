# ADR-0012: Registry onboarding ownership

Status: Accepted

## Context
ADR-0011 created a read-only `residents` projection. The next capability is a
decision: an organization owner should be able to onboard or reject a resident.
The acting identity must be known, but the platform rule forbids registry from
calling identity at request time or importing its code. We also need to prove
who decided what, and prevent two concurrent decisions from overwriting each
other.

## Options considered
1. Call identity over HTTP to validate every token and fetch the actor.
2. Put a plain `X-Actor-Id` header in the request and trust it.
3. Verify the identity-issued JWT locally with the same DEMO signing inputs,
   then resolve ownership entirely from registry's own tables.

Option 1 adds a runtime dependency and another auth contract. Option 2 is
trivially spoofable. Option 3 keeps the boundary at the token wire format and
uses data registry already owns.

## Decision
Adopt option 3.

* Registry adds a local HS256 verifier (`app/core/tokens.py`) configured with
  `REGISTRY_JWT_SECRET`, `REGISTRY_JWT_ISSUER` and `REGISTRY_JWT_AUDIENCE`.
  These match identity's DEMO settings from ADR-0007. No identity code is
  imported and no HTTP call is made.
* Migration `0002` adds `organizations`, `onboarding_decisions` and two
  nullable columns on `residents` (`organization_id`, `onboarding_decided_at`).
  One projected resident may own one DEMO organization; ownership is stored in
  registry, so no role claim is needed in the token.
* The state machine is deliberately small: `pending -> onboarded | rejected`,
  and both terminal states are final. `can_transition` is a pure function with
  unit tests; invalid attempts return 409.
* `POST /v1/organizations` creates an owner's organization (401 without a
  valid token, 409 on a second attempt). `POST
  /v1/residents/{identity_id}/onboarding` requires the actor to be that
  organization's owner (403 otherwise) and writes the new status plus an
  append-only audit row in one transaction. The resident row is locked with
  `SELECT ... FOR UPDATE` before the decision.
* `GET /v1/organizations` and `GET /v1/residents` expose only registry-owned
  fields; no email, display name or password hash is copied.

## Consequences
* Onboarding is independently deployable and auditable inside registry.
* The symmetric key is now shared by two services. For a local DEMO this is
  acceptable, but a real deployment must replace it with asymmetric signing
  (RS256) so registry holds only a public key. This is a documented limitation,
  not a claim of production security.
* Every decision creates one audit row; the demo cleanup deletes it with the
  fixture rows so the projection stays empty between steps.
* Admin roles, invitations and transitions out of terminal states are left for
  a later step; they are not silently added here.
