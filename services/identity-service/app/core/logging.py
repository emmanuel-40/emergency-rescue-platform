"""Structured logging with a request-scoped correlation id.

Business events will carry the same id in their envelope later, so a single
id must be able to follow a request across HTTP, the database, RabbitMQ and
the outbox relay. A ContextVar is used instead of a global because workers
handle concurrent requests in the same process.
"""

from __future__ import annotations

import json
import logging
import sys
from contextvars import ContextVar
from typing import Any

CORRELATION_ID: ContextVar[str] = ContextVar("correlation_id", default="")

# Fields already represented explicitly in the payload, or private internals.
_RESERVED_FIELDS = {
    "args", "asctime", "color_message", "created", "exc_info", "exc_text", "filename", "funcName",
    "levelname", "levelno", "lineno", "module", "msecs", "message", "msg", "name",
    "pathname", "process", "processName", "relativeCreated", "stack_info",
    "taskName", "thread", "threadName",
}


class JsonFormatter(logging.Formatter):
    """Emit one JSON object per line so log shippers can index fields."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": self.formatTime(record, "%Y-%m-%dT%H:%M:%S%z"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "correlation_id": CORRELATION_ID.get() or None,
            "service": record.name.split(".", 1)[0],
        }
        # Structured fields supplied via `extra=` become top-level JSON keys.
        for key, value in record.__dict__.items():
            if key not in _RESERVED_FIELDS and not key.startswith("_"):
                payload[key] = value
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


def configure_logging(level: str) -> None:
    """Replace default handlers once at process startup.

    We do not use dictConfig here: uvicorn would then reconfigure the root
    logger and silently drop our formatter for access logs.
    """
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level.upper())
