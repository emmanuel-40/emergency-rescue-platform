"""Liveness and readiness for the dispatch projection service."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Response, status

from app.core.config import Settings, get_settings
from app.db.session import build_engine, check_database

router = APIRouter(tags=["health"])


@router.get("/healthz")
def healthz() -> dict[str, str]:
    settings: Settings = get_settings()
    return {"status": "ok", "service": settings.service_name, "environment": settings.environment}


@router.get("/readyz")
async def readyz(response: Response) -> dict[str, Any]:
    settings = get_settings()
    engine = build_engine(settings)
    try:
        postgres = await check_database(engine)
    finally:
        await engine.dispose()
    ready = postgres
    if not ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return {
        "status": "ready" if ready else "not_ready",
        "dependencies": {"postgres": "up" if postgres else "down"},
    }
