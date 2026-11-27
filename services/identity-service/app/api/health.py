"""Health endpoints used by Compose, and later by Kubernetes probes."""

from __future__ import annotations

from fastapi import APIRouter

router = APIRouter(tags=["health"])


@router.get("/health/live")
def live() -> dict[str, str]:
    """Liveness means the process can serve HTTP. No dependency checks here."""
    return {"status": "alive"}


@router.get("/health/ready")
def ready() -> dict[str, object]:
    """Readiness is a deliberate stub at this stage.

    Postgres, Redis and RabbitMQ do not exist yet in this step. Reporting
    "ready" with an empty dependency map is honest; claiming real readiness
    here would be misleading. Real checks arrive with the infrastructure step.
    """
    return {"status": "ready", "dependencies": {}}
