"""Health endpoints used by Compose and later by Kubernetes probes."""

from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.core.config import get_settings
from app.core.readiness import build_readiness, check_dependencies

router = APIRouter(tags=["health"])


@router.get("/health/live")
def live() -> dict[str, str]:
    """Liveness means the process can serve HTTP; no dependency checks here."""
    return {"status": "alive"}


@router.get("/health/ready")
async def ready() -> JSONResponse:
    """Both Postgres and RabbitMQ are critical to this service (ADR-0003)."""
    reports = await check_dependencies(get_settings())
    code, payload = build_readiness(reports)
    return JSONResponse(status_code=code, content=payload)
