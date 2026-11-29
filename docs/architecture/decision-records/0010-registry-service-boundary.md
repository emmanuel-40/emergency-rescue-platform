# ADR-0010: Registry service boundary

Status: Accepted

## Context
Identity now emits `identity.registered` events. The next capability is a
registry that knows which DEMO people exist so onboarding, organizations and
incidents can reference them later. The platform rule is that services never
read each other's tables or import each other's code. A tempting shortcut is
to let registry query `identity.identities` or import identity's Pydantic
models; either would couple the services and make independent deployment
impossible.

## Options considered
1. Add registry endpoints inside the identity service and reuse its database.
2. Create a registry service that queries identity's database read-only.
3. Create a registry service with its own database, role and wire-format copy.

Option 1 collapses two bounded contexts into one deployable and defeats the
purpose of the demo. Option 2 is simpler to write but breaks database
ownership: schema changes in identity would break registry at runtime.
Option 3 keeps the contract at the message boundary.

## Decision
Adopt option 3.

* `services/registry-service` is a separate Python package and container.
  Its settings are prefixed `REGISTRY_`, it publishes loopback port 8002, and
  it uses the `registry` Postgres role and `registry` database created by
  `docker/init/01-registry.sh`. Identity keeps its own role and database.
* Registry consumes the event through RabbitMQ only. It stores a local
  `residents` projection with an `onboarding_status` it owns; identity's
  email, display name and password hash are never copied into that projection.
* Common plumbing (typed config, JSON logging, OTel console tracing, readiness
  probes, session factory) is **duplicated** in each service. Duplication is
  deliberate: a shared Python package would create a code dependency between
  services and make the "no cross-service imports" rule unenforceable.
* Compose profiles keep `identity`, `outbox`, `registry`,
  `registry-consumer`, `identity-tests` and `registry-tests` independent, so
  this 2-core laptop runs one slice at a time. Infrastructure still publishes
  no host ports.

## Consequences
* Registry can be deployed, migrated and restarted without touching identity.
* The event envelope is now a public contract. Changing it requires a
  compatibility plan in both services; ADR-0011 defines the accepted subset.
* Duplicated plumbing must be kept in sync manually. That is acceptable for a
  demo with two services; a third would justify revisiting this decision.
* A separate `registry` role cannot read `identity.identities`, and the init
  script revokes the default `PUBLIC` CONNECT grant on both databases. The
  ownership rule is therefore enforceable by the database, not just docs.
