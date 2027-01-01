# ADR-0023: Dispatch projection consumer for incident events

## Context

Incident now emits integration events (`incident.reported/triaged/resolved/cancelled`) via an outbox worker to RabbitMQ (`incident.events`). We need a separate service to consume these events without coupling to incident's database.

## Options

1. Dispatch service reads incident DB directly.
   *Pro:* simple. *Con:* breaks service boundary/ownership.
2. Separate dispatch projection service with its own DB and idempotent consumer.
   *Pro:* preserves boundaries, supports at-least-once delivery, enables async workflows.
   *Con:* eventual consistency and duplicate handling required.
3. Synchronous API calls from incident to dispatch.
   *Pro:* immediate. *Con:* coupling and availability risk.

## Decision

Option 2. Create `dispatch-service` (own DB/role/migration). It consumes `incident.events` with a durable queue, dedupes by `event_id` (inbox table), and upserts a `dispatch_incident_projection` row. Invalid messages are acked/discarded; transient DB failures nack+requeue with capped exponential backoff + jitter. Delivery is at-least-once.

## Consequences

- Dispatch can evolve independently; no cross-service DB reads.
- Projection is eventually consistent.
- Consumers must remain idempotent; inbox/event_id provides dedupe.
- DEMO scope only: projection/read model, no real dispatching or external notifications.
