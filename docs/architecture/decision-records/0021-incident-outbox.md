# ADR-0021: Incident transactional outbox (no publisher yet)

## Context

Incident state changes (reported/triaged/cancelled) are stored and audit-trailed
in the incident database, but no integration event is recorded for other services.
Publishing directly from the API would risk lost/duplicate events on crashes.

## Options

1. Publish to RabbitMQ directly in the API request.
   *Pro:* simple. *Con:* dual-write; crash can lose event or publish without commit.
2. Add an incident-owned outbox table written in the same DB transaction.
   *Pro:* atomic with state+audit; supports later reliable relay. *Con:* extra table/worker later.
3. Reuse identity outbox table.
   *Pro:* fewer tables. *Con:* breaks service DB ownership.

## Decision

Option 2. Add incident-owned outbox_events (same shape as identity outbox) and
write one outbox row in the same transaction as the incident state change and
incident_status_events audit row. Event types: incident.reported,
incident.triaged, incident.cancelled. Payload carries IDs/status only (no
description/PII). No publisher worker in this step.

## Consequences

- State, audit trail, and integration event intent commit or roll back together.
- Events are not published yet; a future incident outbox worker/consumer will relay them.
- Payload is minimal to avoid leaking report content across service boundaries.