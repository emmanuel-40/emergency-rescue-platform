# ADR-0009: Outbox publisher worker

Status: Accepted

## Context
ADR-0008 made registration and its event atomic in Postgres, but the event
rows are still unpublished. A consumer cannot learn about a new identity until
some process moves those rows to RabbitMQ. The relay must not make signup
depend on the broker, must not publish the same row twice from two workers,
and must survive transient broker outages on a 2-core laptop.

## Options considered
1. Publish from the request handler and treat the outbox as a backup only.
2. Poll the outbox from a separate worker, claiming rows with
   `FOR UPDATE SKIP LOCKED` and publishing with broker confirms.
3. Run a logical-decoding connector that streams inserts straight to AMQP.

Option 1 reintroduces the dual-write failure that ADR-0008 removed. Option 3
needs WAL settings and an extra connector, which is excessive for a local
demo. Option 2 keeps the HTTP path independent and gives us bounded, testable
batching.

## Decision
Adopt option 2 as a separate Compose service in the `outbox` profile.

* `publish_pending` selects at most `IDENTITY_OUTBOX_BATCH_SIZE` rows where
  `published_at IS NULL` and `next_attempt_at <= now()`, ordered by
  `next_attempt_at, occurred_at`, with `FOR UPDATE SKIP LOCKED`. Other workers
  skip claimed rows instead of blocking.
* The worker holds one short Postgres transaction across the publish calls,
  then commits the outcome in the same transaction. This avoids a lease
  column for a single-worker demo. If the process dies after the broker
  accepts but before the commit, the event is delivered again: delivery is
  **at least once**, so consumers must deduplicate on `event_id`.
* `RabbitMQBroker` declares a durable topic exchange `identity.events` and
  publishes persistent JSON messages with `message_id = event_id` and the
  routing key set to the event type. The aio-pika channel uses publisher
  confirms, so `published_at` is set only after the broker acknowledges.
* On failure the row stays pending: `attempts` increases, `last_error` keeps
  only the exception class name (messages can contain credentials), and
  `next_attempt_at` moves to `now + min(base * 2 ** (attempts - 1), max)`.
  Defaults are 1 s base, 60 s cap, 2 s poll interval; `asyncio.CancelledError`
  is a `BaseException` in Python 3.12, so shutdown is not counted as a failure.
* The worker has its own engine and broker connection and is closed in a
  `finally` block. It never imports the FastAPI app or the identity tables
  belonging to another service.

## Consequences
* Identity registration remains independent of RabbitMQ availability, while
  the `identity-tests` profile now waits for a healthy broker before running.
* A second worker can be started safely later: `SKIP LOCKED` prevents two
  workers from claiming the same row at the same time.
* Consumers must be idempotent on `event_id`; this is a documented contract,
  not an implementation detail.
* Redis stays optional and unused here; ADR-0003 is unchanged.
* The integration test publishes through the real broker to a temporary
  exclusive queue, asserts the envelope and routing key, verifies the
  `published_at` mark, and deletes its DEMO rows afterwards.
