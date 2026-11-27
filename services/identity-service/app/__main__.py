"""Run with ``python -m app`` from services/identity-service."""

from __future__ import annotations

import uvicorn

from app.core.config import get_settings


def main() -> None:
    settings = get_settings()
    uvicorn.run(
        "app.main:app",
        host=settings.host,
        port=settings.port,
        # Our JSON formatter owns every record. Uvicorn's own access log is
        # emitted outside the request context and would lose the correlation
        # id, so the app emits its own structured access log instead.
        log_config=None,
        access_log=False,
    )


if __name__ == "__main__":
    main()
