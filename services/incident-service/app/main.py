"""Application assembly for the incident service."""

from __future__ import annotations

import logging
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response

from app.api.health import router as health_router
from app.api.incidents import router as incidents_router
from app.core.config import Settings, get_settings
from app.core.logging import CORRELATION_ID, configure_logging
from app.core.tracing import attach_correlation_id, setup_tracing
from app.db.session import build_engine, build_sessionmaker

settings: Settings = get_settings()
configure_logging(settings.log_level)
setup_tracing(settings)

logger = logging.getLogger("incident.access")
MAX_CORRELATION_ID_LENGTH = 64


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Open the incident DB engine for the process lifetime."""
    engine = build_engine(settings)
    app.state.engine = engine
    app.state.sessionmaker = build_sessionmaker(engine)
    try:
        yield
    finally:
        await engine.dispose()


def create_app() -> FastAPI:
    """Build the app so tests can create isolated instances."""
    application = FastAPI(
        title="Incident Service (DEMO)",
        description="Simulated incident intake. Not a real emergency service.",
        lifespan=lifespan,
    )

    @application.middleware("http")
    async def access_log(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        response = await call_next(request)
        logger.info(
            "request completed",
            extra={
                "method": request.method,
                "path": request.url.path,
                "status_code": response.status_code,
            },
        )
        return response

    @application.middleware("http")
    async def correlation_id(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        supplied = request.headers.get("x-correlation-id", "")
        incoming = (
            supplied
            if 0 < len(supplied) <= MAX_CORRELATION_ID_LENGTH
            else str(uuid.uuid4())
        )
        token = CORRELATION_ID.set(incoming)
        attach_correlation_id(incoming)
        try:
            response = await call_next(request)
            response.headers["X-Correlation-ID"] = incoming
            return response
        finally:
            CORRELATION_ID.reset(token)

    application.include_router(health_router)
    application.include_router(incidents_router)
    return application


app = create_app()
