# ADR-0022: Incident outbox publisher worker

## Context

ADR-0021 stores incident integration events atomically in an incident-owned
`outbox_events` table, but nothing publishes them. The API must not publish
directly to RabbitMQ (dual-write risk).

## Options

1. Publish from the API request path.
   *Pro:* immediate. *Con:* crash can publish/lose inconsistently with DB commit.
2. Separate relay worker polling the outbox table.
   *Pro:* atomic write in DB; broker outage tolerated; simple DEMO ops model.
   *Con:* at-least-once delivery and polling delay.
3. DB logical decoding/CDC.
   *Pro:* no polling. *Con:* too complex for this demo.

## Decision

Option 2. Add `incident-outbox` as a separate Compose-profile worker
(`python -m app.outbox.worker`). It claims pending rows with
`FOR UPDATE SKIP LOCKED`, publishes to durable topic exchange `incident.events`
(routing key = event type) with publisher confirms and persistent messages,
then marks `published_at`. Failures increment attempts, store error class only,
and schedule retry with capped exponential backoff plus jitter. Delivery is
at-least-once; consumers must dedupe on `event_id`.

## Consequences

- No dual-write between incident DB and broker.
- At-least-once delivery requires idempotent consumers (future).
- Single DEMO worker holds the row lock during publish; acceptable for low volume.
- Jitter reduces retry synchronization across workers. The same capped-exponential+full-jitter approach was aligned in identity outbox and registry consumer retry paths for consistency.
