# ADR-0007: Login and short-lived access tokens

Status: Accepted

## Context
ADR-0006 added registration with Argon2id hashes but no way to prove identity
on a later request. The platform needs a demonstration of authenticated access
that works locally without extra infrastructure, while keeping the DEMO label
honest: no real credentials, no real agency data, no security guarantee.

## Options considered
1. Opaque random tokens stored in Redis, checked on every request.
2. Signed HS256 JWTs with a short TTL, verified locally by the identity service.
3. Server-side session cookies with a session table.

Option 1 makes Redis a hard dependency for every authenticated request,
undoing the graceful-degradation decision in ADR-0003. Option 3 adds another
table and cookie/CSRF handling that a simulated API does not need. Option 2 is
stateless, needs no new service, and can be verified with a small unit test
suite.

## Decision
Adopt option 2.

* `POST /v1/auth/login` accepts an email and password, calls `authenticate`,
  and returns `{access_token, token_type: bearer, expires_in}` on success.
  An unknown email, an inactive identity and a wrong password all produce the
  same generic `401 invalid credentials` so the endpoint does not enumerate
  users.
* `app/core/tokens.py` signs HS256 JWTs with `sub`, `iat`, `exp`, `iss` and
  `aud`. Verification pins the algorithm, audience and issuer and requires all
  five claims. The TTL defaults to 900 seconds and is configurable.
* `GET /v1/identities/me` uses a `get_current_identity` dependency that decodes
  the bearer token, resolves the `sub` UUID, and rejects with
  `401 invalid or missing access token` plus `WWW-Authenticate: Bearer`.
* The signing key comes from `IDENTITY_JWT_SECRET`. Its default is explicitly
  `demo_only_jwt_secret_change_me_12345`; Compose and both `.env.example` files
  document that it must be overridden outside the demo.
* `verify_password` now catches all `argon2` verification errors, so a legacy
  backfilled hash yields a clean 401 rather than a 500.

## Consequences
* Redis remains optional; authentication reads only the identity database.
* Tokens cannot be revoked before expiry because there is no denylist. Logout
  and revocation are deferred to hardening, and the short TTL bounds exposure.
* Anyone with the DEMO signing key can mint tokens, which is acceptable only
  because every credential in this repository is labelled DEMO and no real
  service is exposed.
* Password hashes still never appear in a response; `/me` reuses `IdentityRead`.
* DB-backed login tests run in the `identity-tests` profile, so CI stays
  database-free, and they clean up their own DEMO rows.
