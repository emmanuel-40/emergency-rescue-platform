# ADR-0008: Transactional outbox for identity events

Status: Accepted

## Context
Registration, login and tokens are complete, but no other component can learn
that an identity was created. A naive `POST` to RabbitMQ inside the request
would create a dual-write problem: the database commit could fail after the
message was published, or the publish could fail after the commit. Either case
leaves the system inconsistent. We need the event to share the fate of the row
that caused it, without making the broker part of that transaction.

## Options considered
1. Publish directly to RabbitMQ during registration and ignore failures.
2. Write an event row in the same Postgres transaction, then publish it later.
3. Use Postgres logical decoding / change data capture to stream row changes.

Option 1 is not atomic and loses events on broker failures. Option 3 is
powerful but requires WAL configuration and a connector, which is excessive
for a local demo on a 2-core laptop. Option 2 is the standard transactional
outbox and needs only a table and a future worker.

## Decision
Adopt option 2, in two small steps.

This step adds `identity.outbox_events` via migration `0003` and writes an
`identity.registered` row inside the **same** `AsyncSession.commit()` as the
new identity. The id and role are generated in the service so the event can
reference them before the INSERT. A uniqueness violation rolls back both rows,
which the DB-backed test proves by registering twice and asserting exactly one
identity and one event.

The payload contains only `identity_id` and `role`: no email, password or
hash is copied into a message other services may read. The table includes
`published_at`, `attempts`, `last_error` and `next_attempt_at`, plus a partial
index `ix_outbox_events_pending`, ready for the publisher step. No process
publishes yet, so events correctly remain `published_at IS NULL`.

## Consequences
* Registration is atomic again: a failed insert leaves no orphan event, and a
  committed identity always has an event to publish.
* Outbox rows accumulate until the next step adds the publisher; they are
  DEMO rows and are cleaned up by the integration test.
* The future publisher must be at-least-once, so consumers will have to be
  idempotent; the event id is available as the natural deduplication key.
* Only identity reads or writes this table. Other services will communicate
  through published events, never through identity's tables or code.
* CI remains database-free; the atomicity guarantee is verified only in the
  `identity-tests` profile.
