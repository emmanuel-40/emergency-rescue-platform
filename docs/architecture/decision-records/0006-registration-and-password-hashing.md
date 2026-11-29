# ADR-0006: Registration endpoint and Argon2id passwords

Status: Accepted

## Context
ADR-0005 created an empty `identities` table. The next useful capability is
creating a DEMO identity through HTTP. Passwords must never be stored or
returned in plain text, and email uniqueness must stay enforced by PostgreSQL
rather than by a racy application-side check. CI has no database, so normal
unit tests must remain database-free while a separate job proves persistence.

## Options considered
1. Accept a plain password column and check duplicates with a SELECT first.
2. Hash with a fast general-purpose digest such as SHA-256 and validate in Python.
3. Hash with Argon2id via `argon2-cffi`, rely on the partial unique index, and
   run DB-backed tests in a separate Compose profile.

Option 1 stores credentials insecurely and has a check-then-insert race.
Option 2 is vulnerable to offline brute force because SHA-256 is fast.
Option 3 uses a memory-hard, salted KDF and lets the database arbitrate
uniqueness atomically.

## Decision
Adopt option 3.

* Migration `0002` adds a NOT NULL `password_hash` column, backfilling any old
  DEMO row before enforcing the constraint.
* `IdentityCreate` validates `EmailStr`, a 1–120 character display name and a
  12–128 character password with Pydantic v2. `IdentityRead` is a public
  projection that contains no password or hash.
* `PasswordHasher` from `argon2-cffi` produces Argon2id hashes; `verify_password`
  is ready for the future login endpoint.
* `POST /v1/identities` returns 201 with `IdentityRead`, or 409 when the
  service translates the database `IntegrityError` into
  `EmailAlreadyActiveError`.
* A session-per-request dependency is built from the engine created in the
  FastAPI lifespan.
* DB-backed tests live in `tests/integration/` and are skipped by default via
  `tests/conftest.py`. `Dockerfile.test` builds an image with dev dependencies
  and the `identity-tests` Compose profile runs those tests against `db`.

## Consequences
* CI stays fast and database-free: it validates hashing, schemas and the 409
  mapping, while persistence is proven by the separate Compose job.
* Only the hash is stored; no endpoint can return a password or hash because
  the response model has no such field.
* A duplicate active email still fails at the database level, so concurrent
  registrations cannot both succeed.
* The test image is not used by the running service; the normal `identity`
  profile stays small.
* This is registration only. There is no login, token, role assignment or
  real personal data; `role` remains the schema default `citizen`.
