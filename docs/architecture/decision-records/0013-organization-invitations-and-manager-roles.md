# ADR-0013: Organization invitations and manager roles

Status: Accepted

## Context
ADR-0012 gave one projected resident ownership of one DEMO organization and
allowed that owner to decide on residents. A single owner cannot model a team:
the next roadmap item is to let an owner invite another projected resident and
let that invitee help with onboarding decisions. Authorization must stay inside
registry; identity remains the source of the signed token only, and registry
must not import identity code or call identity at request time.

## Options considered
1. Add a global `manager` role to identity's JWT claims and trust it in every
   service.
2. Let any authenticated resident self-assign a manager role by posting their
   identity id.
3. Store organization-scoped memberships and invitations in registry, with the
   owner inviting and the invitee accepting using its own token.

Option 1 couples the services through a role contract and lets a token remain
authoritative after membership is revoked. Option 2 is trivially spoofable.
Option 3 keeps the role local, auditable and revocable, using the same token
verification boundary already accepted in ADR-0012.

## Decision
Adopt option 3.

* Migration `0003` adds `organization_members` with `owner | manager` roles and
  `organization_invitations` with `pending | accepted | revoked` status. It
  backfills an owner membership for every organization created by step 11. New
  organizations add their owner membership in the same transaction as creation.
* The role is registry-scoped: the identity-issued JWT still carries no role
  claim. A manager is identified by `(organization_id, identity_id)` in
  registry, and the manager can make the same onboarding decisions as the owner.
* Only an owner can create or revoke an invitation. The invited identity must
  accept with its own token; another identity cannot accept on its behalf.
  Accepting writes the manager membership and marks the invitation accepted in
  one transaction.
* Invitation rows are unique per organization and invitee. A pending or accepted
  invitation cannot be duplicated; a revoked invitation can be reactivated by
  the owner instead of adding a second row.
* `POST /v1/organizations/{id}/invitations` and `GET
  /v1/organizations/{id}/invitations` are limited to that organization's owner
  or managers. `GET /v1/organizations/{id}/members` uses the same rule.
  `POST /v1/invitations/{id}/accept` requires the invitee token; `POST
  /v1/invitations/{id}/revoke` requires the owner token.
* Organization and invitation rows are locked with `SELECT ... FOR UPDATE`
  where authorization and uniqueness could otherwise race. As before, errors
  are mapped to 401/403/404/409 and no identity-owned fields are copied.

## Consequences
* An owner can delegate onboarding work without changing identity or trusting a
  long-lived role claim in a token.
* Revoking a manager is deliberately out of scope for this step: `owner` is a
  separate membership row, and accepted invitations remain terminal. Revoking
  memberships needs its own state/history decision later.
* The shared DEMO signing key limitation from ADR-0012 still applies. This does
  not claim production authorization security.
* Migration `0003` must run before the new endpoints are used; host tests skip
  DB-backed verification, while the `registry-tests` profile exercises the real
  Compose database and cleans up every DEMO row it creates.
