"""Health endpoints used by Compose, and later by Kubernetes probes."""

from __future__ import annotations

import logging

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.core.config import get_settings
from app.core.readiness import build_readiness, check_dependencies

router = APIRouter(tags=["health"])
logger = logging.getLogger("identity.readiness")


@router.get("/health/live")
def live() -> dict[str, str]:
    """Liveness means the process can serve HTTP. No dependency checks here."""
    return {"status": "alive"}


@router.get("/health/ready")
async def ready() -> JSONResponse:
    """Report real dependency state.

    Critical failures return 503 so orchestrators stop sending traffic.
    Redis failure returns 200 with status "degraded" because identity can
    still serve requests; only GPS caching and realtime fan-out degrade.
    """
    reports = await check_dependencies(get_settings())
    code, payload = build_readiness(reports)
    if any(not report.ok and not report.critical for report in reports):
        logger.warning("optional dependency unavailable; running degraded")
    return JSONResponse(status_code=code, content=payload)
