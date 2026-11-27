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
