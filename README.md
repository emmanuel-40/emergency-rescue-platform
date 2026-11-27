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
Readiness is a documented stub until infrastructure is added.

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
```

Stop without losing Postgres data:
```powershell
docker compose --profile identity down
```
