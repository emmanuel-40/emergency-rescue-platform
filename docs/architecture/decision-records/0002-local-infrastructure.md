# ADR-0002: Local infrastructure via Docker Compose

Status: Accepted

## Context
The platform needs PostgreSQL with PostGIS, Redis and RabbitMQ to demonstrate
real database constraints, ephemeral location state and durable business
events. The developer has a 2-core Windows laptop, no paid services, and must
be able to run the stack offline after pulling the repo. The same container
images will later be reused under Kubernetes, with configuration only through
environment variables.

## Options considered
1. SQLite plus in-memory fakes for Redis and RabbitMQ.
2. Paid managed instances of Postgres, Redis and RabbitMQ.
3. Real containers via Docker Compose, with healthchecks and named volumes.

Option 1 cannot demonstrate `SELECT ... FOR UPDATE SKIP LOCKED`, PostGIS
indexes, partial unique indexes or Redis pub/sub faithfully. Option 2 breaks
the no-paid-services constraint and requires network access. Option 3 runs
locally and uses the same images Kubernetes will use.

## Decision
Adopt option 3. Compose starts `postgis/postgis:16-3.5-alpine`, `redis:7-alpine` and
`rabbitmq:3.13-management-alpine`, each with a container healthcheck. Identity
waits for all three with `depends_on: condition: service_healthy`.
Infrastructure containers publish **no host ports**: services reach them by
container name on the Compose network, and host inspection uses
`docker compose exec`. This avoids collisions with other local projects and
keeps demo credentials off the LAN. Only Identity publishes its HTTP port.
Identity has the `identity` Compose profile so `docker compose --profile
identity up -d` starts that service and its dependencies only; later services
get their own profiles. Credentials live in `.env` (gitignored) with defaults
in `.env.example`, and are clearly labelled as demo-only. Postgres data uses a
named volume; Redis persistence is deliberately disabled because Redis holds
only ephemeral data. Mailpit, Prometheus, Grafana and Envoy are added in later
steps when the services that need them exist.

```mermaid
flowchart LR
  B[Browser] --> I[identity container]
  I --> DB[(Postgres + PostGIS)]
  I --> R[(Redis: ephemeral)]
  I --> Q[[RabbitMQ: durable events]]
```

## Consequences and trade-offs
- `docker compose up` is now required for full local runs; pure `pytest`
  unit tests still work without Docker.
- The identities service image installs production dependencies only; dev
  tools stay in the host virtualenv.
- Health of the *containers* is checked by Docker, but the application's
  `/health/ready` is still a stub. Real dependency checks are the next step.
- Demo credentials are weak by design. They must never be used outside the
  local simulation.
- RabbitMQ's management UI is not published; use `docker compose exec rabbitmq rabbitmq-diagnostics status` instead.
- Starting the whole platform is intentionally impossible with one profile; an
  occasional full-stack run will use an explicit `all` profile later.
