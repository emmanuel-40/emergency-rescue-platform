# Emergency Response Platform (Simulation)

A distributed backend (Python, FastAPI) that simulates
emergency reporting, dispatch and live tracking.
All data is simulated. Not a real emergency service.

> Status: foundation phase. See docs/roadmap.md.

## Run the identity service skeleton (step 1)

```powershell
cd services/identity-service
python -m venv .venv
.\.venv\Scripts\python -m pip install -e ".[dev]"
.\.venv\Scripts\python -m pytest
.\.venv\Scripts\python -m app
```

The server listens on `http://localhost:8001`. Check
`/health/live`, `/health/ready` and `/docs`.
`/health/ready` probes the real dependencies; see the Compose section below.

## Start the local infrastructure (step 2)

```powershell
# From the repository root
Copy-Item .env.example .env   # optional: override demo defaults
docker compose config --quiet
docker compose --profile identity up -d
docker compose ps
```

`--profile identity` starts Identity and only the infrastructure it needs.
Later services get their own profiles, so we never run the full platform on
one laptop. Infrastructure containers publish no host ports — they are
reached by container name on the Docker network. See ADR-0002.

Useful checks:
```powershell
docker compose exec db psql -U identity -d identity -c "SELECT PostGIS_Version();"
docker compose exec redis redis-cli ping
docker compose exec rabbitmq rabbitmq-diagnostics -q ping
Invoke-WebRequest http://localhost:8001/health/live
Invoke-WebRequest http://localhost:8001/health/ready
```

`/health/ready` returns `ready` when Postgres, Redis and RabbitMQ all answer.
Postgres and RabbitMQ are critical (failure → HTTP 503); Redis is optional, so
losing it returns 200 with `degraded`. To see graceful degradation yourself:
```powershell
docker compose stop redis
Invoke-WebRequest http://localhost:8001/health/ready
docker compose start redis
```

Stop without losing Postgres data:
```powershell
docker compose --profile identity down
```

## CI and tracing (step 4)

`.github/workflows/ci.yml` runs on every push to `main` and every pull request:
Ruff, mypy and pytest with Python 3.12. Run the same three commands locally
before pushing so CI never surprises you.

FastAPI emits a server span per request, and our middleware adds the same
`X-Correlation-ID` as the JSON logs to it. Locally spans are printed to
stdout; a collector is not needed. See ADR-0004.

## Identity database (step 5)

Identity owns the `identity` database and its tables; no other service imports
`app.db`. The schema is managed by Alembic, never by `create_all`:

```powershell
docker compose --profile identity up -d
docker compose exec identity alembic upgrade head
docker compose exec db psql -U identity -d identity -c "\dt"
```

The `identities` table has a role check constraint and a partial unique index
so only one **active** identity can use an email. Seed data is DEMO-only.
See ADR-0005.

## Registration (step 6)

`POST /v1/identities` accepts `email`, `display_name` and `password`, returns
201 with a public identity (never a password or hash), and returns 409 for a
duplicate active email. Passwords are hashed with Argon2id. See ADR-0006.

```powershell
docker compose exec identity alembic upgrade head
docker compose --profile identity-tests run --rm identity-tests
```

Host `pytest` skips the database-backed tests; the `identity-tests` profile
runs them inside a container against the real Compose database.

## Login (step 7)

`POST /v1/auth/login` exchanges DEMO credentials for a 15-minute signed bearer
token. Send it as `Authorization: Bearer <token>` to `GET /v1/identities/me`.
Unknown emails, inactive identities and wrong passwords all return the same
generic 401. The signing key defaults to a DEMO-only value in `.env.example`
and must be overridden outside the local demo. See ADR-0007.

```powershell
docker compose --profile identity-tests run --rm identity-tests
```

## Outbox (step 8)

Registration writes an `identity.registered` row into `outbox_events` in the
**same transaction** as the identity, so a failed signup cannot leave a stray
event. The payload carries only an id and role — never an email, password or
hash. A publisher worker is added in the next step; until then events stay
unpublished. See ADR-0008.

```powershell
docker compose exec identity alembic upgrade head
docker compose exec db psql -U identity -d identity -c "SELECT event_type, payload FROM outbox_events;"
```

## Outbox publisher (step 9)

The `outbox` profile runs a separate worker that claims pending rows with
`FOR UPDATE SKIP LOCKED`, publishes them to the durable topic exchange
`identity.events` with broker confirms, and marks them published. Failures get
capped exponential backoff; delivery is at-least-once, so consumers must
deduplicate on `event_id`. See ADR-0009.

```powershell
docker compose --profile outbox up -d identity-outbox
docker compose logs -f identity-outbox
```

## Registry and onboarding (step 10)

Registry is a separate service with its own database and `registry` Postgres
role. Its consumer binds a durable queue to `identity.events`, projects
`identity.registered` into `residents` with an idempotent upsert, and exposes
the result at `GET /v1/residents` on loopback port 8002. It never reads
identity's tables or imports identity's code. See ADR-0010 and ADR-0011.

```powershell
docker compose --profile registry up -d registry
docker compose --profile registry-consumer up -d registry-consumer
docker compose --profile registry-tests run --rm registry-tests
```

## Owner-driven onboarding (step 11)

A projected resident can create one DEMO organization with
`POST /v1/organizations` using their identity Bearer token. That owner can move
a pending resident to `onboarded` or `rejected` with
`POST /v1/residents/{identity_id}/onboarding`. Registry verifies the token
locally (no runtime call to identity), locks the resident row, and writes an
audit row in the same transaction. The signing key is DEMO-only and shared via
`REGISTRY_JWT_SECRET`; see ADR-0012.

```powershell
docker compose --profile registry up -d registry
docker compose --profile registry-tests run --rm registry-tests
```

## Invitations and managers (step 12)

An owner can invite another projected resident with
`POST /v1/organizations/{organization_id}/invitations`. The invitee must accept
with its own Bearer token at `POST /v1/invitations/{invitation_id}/accept`; that
creates an organization-scoped `manager` membership. Owners and managers can
list invitations/members, and managers can make onboarding decisions. Only the
owner can revoke a pending invitation. Roles live in registry, not in the JWT;
see ADR-0013.

```powershell
docker compose exec registry alembic upgrade head
docker compose --profile registry up -d registry
docker compose --profile registry-tests run --rm registry-tests
```

## Incident outbox publisher (step 21)

The `incident-outbox` profile runs a separate worker that claims pending
incident outbox rows with `FOR UPDATE SKIP LOCKED`, publishes them to the
durable topic exchange `incident.events` (routing key = event type) with broker
confirms, and marks them published. Failures get capped exponential backoff with
jitter; delivery is at-least-once, so consumers must dedupe on `event_id`.
Identity/registry retry paths use the same jittered backoff approach. See
ADR-0021 and ADR-0022.

```powershell
docker compose --profile incident up -d --build --wait incident
docker compose exec incident alembic upgrade head
docker compose --profile incident-outbox up -d --build incident-outbox
docker compose logs -f incident-outbox
```

## Incident service boundary (step 13)

Incident is a third bounded context with its own `incident` Postgres role and
database. At that step it exposed only `/health/live` and `/health/ready` on
loopback port 8003; no incident API, token checks or broker consumer existed
yet. Migration `0001` creates a baseline `incidents` table, and readiness probes
only Postgres because no other dependency is used. See ADR-0014.

```powershell
# Fresh volumes run docker/init/02-incident.sh automatically. For an existing
# DEMO volume, bootstrap the role and database explicitly once:
docker compose exec -e INCIDENT_PASSWORD=demo_only_do_not_use db /bin/sh /docker-entrypoint-initdb.d/02-incident.sh
docker compose --profile incident up -d incident
docker compose exec incident alembic upgrade head
docker compose --profile incident-tests run --rm incident-tests
Invoke-WebRequest http://localhost:8003/health/live
Invoke-WebRequest http://localhost:8003/health/ready
```

## Authenticated incident intake (step 14)

Incident now verifies identity's Bearer token locally and exposes
`POST /v1/incidents`, `GET /v1/incidents`, `GET /v1/incidents/{incident_id}`,
`POST /v1/incidents/{incident_id}/cancel`, `GET /v1/incidents/{incident_id}/events`,
plus dispatcher-only `GET /v1/incidents/dispatch/queue` and `POST /v1/incidents/{incident_id}/triage`
on loopback port 8003. Reports are stored with the verified `sub` as opaque
`reporter_identity_id`; reporter reads/cancel/events are actor-scoped. Dispatcher
access is a DEMO allow-list (`INCIDENT_DISPATCHER_IDS`, comma-separated `sub`
UUIDs; no JWT role claim). Missing/not-owned reporter IDs return `404`; invalid
transitions return `409`; non-dispatchers get `403`. Status transitions are
append-audited atomically (`incident_status_events`) under row locks. Intake also
accepts optional WGS84 `latitude`/`longitude` stored as indexed PostGIS
`geography(Point, 4326)`. On an existing local DEMO volume, enable PostGIS once
with `docker compose exec db psql -U identity -d incident -c "CREATE EXTENSION IF NOT EXISTS postgis;"`.
See ADR-0015 through ADR-0020.

```powershell
docker compose exec incident alembic upgrade head
docker compose --profile incident up -d incident
docker compose --profile incident-tests run --rm incident-tests

# Optional real-token smoke: get real identity tokens, stop identity, then use
# them against incident. Incident verifies locally, so no peer is needed.
docker compose --profile identity up -d --wait identity
$suffix = [guid]::NewGuid().ToString("N").Substring(0, 8)
function New-DemoToken([string]$email) {
  $register = @{
    email = $email
    display_name = "DEMO Intake Actor"
    password = "DemoPassword123!"
  } | ConvertTo-Json -Compress
  $created = Invoke-WebRequest -Method Post -Uri http://localhost:8001/v1/identities `
    -ContentType "application/json" -Body $register
  $login = @{
    email = $email
    password = "DemoPassword123!"
  } | ConvertTo-Json -Compress
  $response = Invoke-WebRequest -Method Post -Uri http://localhost:8001/v1/auth/login `
    -ContentType "application/json" -Body $login
  return [pscustomobject]@{
    Token = ($response.Content | ConvertFrom-Json).access_token
    IdentityId = ($created.Content | ConvertFrom-Json).id
  }
}
$alice = New-DemoToken "intake-alice-$suffix@example.com"
$bob = New-DemoToken "intake-bob-$suffix@example.com"
docker compose --profile identity stop identity
docker compose stop redis rabbitmq
docker compose --profile incident up -d --wait incident

# Write compact JSON to files so curl.exe receives it verbatim.
$tempDir = "C:\Users\EZE OLIVER\AppData\Local\Temp\opencode"
function Write-JsonFile([string]$name, [hashtable]$data) {
  $path = Join-Path $tempDir $name
  $json = $data | ConvertTo-Json -Compress
  [System.IO.File]::WriteAllText($path, $json, (New-Object System.Text.UTF8Encoding $false))
  return $path
}
$bodyA = Write-JsonFile "incident-smoke-a.json" @{
  incident_type = "fire"; description = "DEMO fire report for actor A"
  latitude = 51.5074; longitude = -0.1278
}
$bodyB = Write-JsonFile "incident-smoke-b.json" @{
  incident_type = "medical"; description = "DEMO medical report for actor B"
}
curl.exe -sS -X POST http://localhost:8003/v1/incidents `
  -H "Authorization: Bearer $($alice.Token)" -H "Content-Type: application/json" --data-binary "@$bodyA"
curl.exe -sS -X POST http://localhost:8003/v1/incidents `
  -H "Authorization: Bearer $($bob.Token)" -H "Content-Type: application/json" --data-binary "@$bodyB"
curl.exe -sS -H "Authorization: Bearer $($alice.Token)" http://localhost:8003/v1/incidents
curl.exe -sS -H "Authorization: Bearer $($bob.Token)" http://localhost:8003/v1/incidents

# Optional detail/cancel check (same DEMO session): actor A can read/cancel own
# id, actor B gets 404 for the same id (no existence leak), repeat cancel = 409.
$aliceList = (curl.exe -sS -H "Authorization: Bearer $($alice.Token)" http://localhost:8003/v1/incidents | ConvertFrom-Json)
$incidentId = $aliceList[0].id
curl.exe -i -sS -H "Authorization: Bearer $($alice.Token)" "http://localhost:8003/v1/incidents/$incidentId"
curl.exe -i -sS -H "Authorization: Bearer $($bob.Token)" "http://localhost:8003/v1/incidents/$incidentId"
curl.exe -i -sS -X POST -H "Authorization: Bearer $($alice.Token)" "http://localhost:8003/v1/incidents/$incidentId/cancel"
curl.exe -i -sS -X POST -H "Authorization: Bearer $($alice.Token)" "http://localhost:8003/v1/incidents/$incidentId/cancel"

# Optional location check: invalid bounds = 422, half pair = 422.
$badBounds = Write-JsonFile "incident-smoke-bad.json" @{
  incident_type = "fire"; description = "DEMO out of range coordinates"
  latitude = 95.0; longitude = 0.0
}
$halfPair = Write-JsonFile "incident-smoke-half.json" @{
  incident_type = "fire"; description = "DEMO missing longitude"
  latitude = 51.5
}
curl.exe -i -sS -X POST -H "Authorization: Bearer $($alice.Token)" -H "Content-Type: application/json" --data-binary "@$badBounds" http://localhost:8003/v1/incidents
curl.exe -i -sS -X POST -H "Authorization: Bearer $($alice.Token)" -H "Content-Type: application/json" --data-binary "@$halfPair" http://localhost:8003/v1/incidents

# DEMO cleanup: remove only the smoke actors' rows.
docker compose exec db psql -U incident -d incident -c "DELETE FROM incidents;"
docker compose exec db psql -U identity -d identity -c "DELETE FROM outbox_events WHERE aggregate_id IN ('$($alice.IdentityId)', '$($bob.IdentityId)');"
docker compose exec db psql -U identity -d identity -c "DELETE FROM identities WHERE id IN ('$($alice.IdentityId)', '$($bob.IdentityId)');"
Remove-Item $bodyA, $bodyB, $badBounds, $halfPair -Force
```



## Dispatch projection (step 23)

`dispatch-service` is a separate bounded context with its own DB/role. Its
consumer binds a durable queue to `incident.events` and projects
`incident.reported/triaged/resolved/cancelled` into
`dispatch_incident_projection` with inbox dedupe on `event_id` (at-least-once).
Incident also supports dispatcher `resolve` (`triaged -> resolved`) with audit+outbox.

```powershell
docker compose --profile dispatch up -d --build dispatch
docker compose exec dispatch alembic upgrade head
docker compose --profile dispatch up -d --build dispatch-consumer
docker compose --profile dispatch-tests run --build --rm dispatch-tests
```
