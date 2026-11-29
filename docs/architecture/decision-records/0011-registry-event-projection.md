# ADR-0011: Idempotent registry projection

Status: Accepted

## Context
ADR-0009 made outbox delivery at-least-once. Registry therefore must expect
the same `identity.registered` message more than once, and must not treat a
malformed message as a reason to block every later event. It also needs a way
to prove the projection works without contacting identity at request time.

## Options considered
1. Insert a new row per delivery and deduplicate at read time.
2. Upsert keyed on `identity_id` and ack only after the DB commit.
3. Ask identity over HTTP for the current state on every registry read.

Option 1 lets duplicates accumulate and makes every read slower. Option 3
creates a runtime dependency on identity and a new auth contract. Option 2
makes the projection a materialised local copy with a stable primary key.

## Decision
Adopt option 2.

* `registry.residents` has `identity_id` as its primary key and a
  `source_event_id` column for traceability. Migration `0001` creates it with
  an `onboarding_status` check constraint (`pending`, `onboarded`, `rejected`).
* `app/consumer/events.py` validates the wire envelope with Pydantic and
  accepts only `identity_id` and `role` from the payload. Extra fields such as
  email or password hash are ignored, never projected.
* `project()` uses `INSERT ... ON CONFLICT DO NOTHING`, so a redelivered event
  commits no second row. The message is acked only after the commit succeeds.
* A malformed message is logged with the exception class name and acked as
  discarded: one bad DEMO message cannot starve the queue. A database failure
  is nacked with requeue after a bounded pause (2 s default); the failure is
  retried by RabbitMQ rather than by a tight loop in the process.
* The consumer sets the JSON-log correlation id from `event_id`, so one event
  can be followed from identity's outbox through the broker into registry.
* `GET /v1/residents` is the read model used to verify the projection. It
  exposes no credentials and never queries identity.

## Consequences
* Delivery remains at-least-once end to end, but the registry read model is
  exactly-once per identity.
* The queue `registry.identity-events` is durable and bound with the routing
  key `identity.registered`; its binding is re-declared on every start.
* A discarded invalid event is not recoverable automatically. That is fine for
  a DEMO and is documented rather than hidden.
* Registry owns onboarding status from this point on; identity has no opinion
  about it. Later onboarding endpoints can transition it locally.
