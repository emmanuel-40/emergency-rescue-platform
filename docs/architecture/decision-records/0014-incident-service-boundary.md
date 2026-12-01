# ADR-0014: Incident service boundary

Status: Accepted

## Context
Identity and registry now own separate databases, roles and deployables. The
next roadmap capability is incident intake: a citizen report should become a
durable record that later triage and dispatch steps can reference. The platform
rule remains that services never read each other's tables or import each other's
code. Adding incident tables to the registry database, or letting incident query
`registry.residents`, would couple two bounded contexts and make independent
deployment impossible.

## Options considered
* Add incident endpoints and tables to the registry service.
* Give incident a read-only connection to the registry database.
* Create a third service with its own database, role, settings prefix and
  container, communicating only through stable wire contracts.

Option 1 hides two contexts behind one deployable and forces registry and
incident to release together. Option 2 is convenient for looking up reporters,
but turns registry's schema into a runtime dependency of incident. Option 3
preserves database ownership and keeps future event contracts explicit.

## Decision
Adopt option 3 for the boundary only.

* `services/incident-service` is a separate Python package and container. Its
  settings are prefixed `INCIDENT_`, it publishes loopback port 8003, and it
  uses the `incident` Postgres role and database created by
  `docker/init/02-incident.sh`. Identity and registry keep their own roles.
* Common plumbing (typed config, JSON logging, OTel console tracing, bounded
  readiness probe, async session factory) is duplicated again. ADR-0010
  warned that a third service would justify revisiting this; we accept the
  duplication for one more step and will extract a shared **non-domain**
  bootstrap package only when a fourth service appears. That package must
  never expose database models or service handlers.
* Alembic migration `0001` creates an `incidents` baseline table with an opaque
  `reporter_identity_id`. It stores the UUID only; incident does not read
  identity's email, password hash or profile. No incident API, token
  verification, broker consumer or location logic is part of this step.
* Readiness probes Postgres only. RabbitMQ and Redis are not dependencies of
  this boundary, so reporting them as critical would be misleading. ADR-0003
  semantics still apply to the dependencies a service actually uses.
* Compose profiles `incident` and `incident-tests` keep the service and its
  DB-backed tests independent. Infrastructure still publishes no host ports.

## Consequences
* Incident can be migrated, restarted and deployed without touching identity
  or registry, and its role cannot connect to either peer database.
* The baseline table is schema-only until a later step adds an authenticated
  intake endpoint; it is not a complete incident-reporting feature.
* Duplicated plumbing grows to three copies. The mirrors must be kept in sync
  manually until the fourth-service extraction described above.
* Adding an identity reference as an opaque UUID avoids a cross-service FK.
  Later steps must verify tokens locally or consume an event; they must not
  introduce a live query against identity's database.
