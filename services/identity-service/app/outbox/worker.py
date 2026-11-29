"""Long-running outbox relay: ``python -m app.outbox.worker``.

The worker is a separate Compose profile, not part of the HTTP process, so
identity requests never depend on the broker being reachable.
"""

from __future__ import annotations

import asyncio
import logging

from app.core.config import Settings, get_settings
from app.core.logging import configure_logging
from app.db.session import build_engine, build_sessionmaker
from app.outbox.broker import RabbitMQBroker
from app.outbox.publisher import publish_pending

logger = logging.getLogger("identity.outbox.worker")


async def run(settings: Settings) -> None:
    """Poll until cancelled, then always close the broker and the engine."""
    engine = build_engine(settings)
    factory = build_sessionmaker(engine)
    broker = RabbitMQBroker(settings.rabbitmq_url)
    await broker.connect()
    try:
        while True:
            result = await publish_pending(factory, broker.publish, settings)
            if result.claimed:
                logger.info(
                    "outbox cycle",
                    extra={
                        "claimed": result.claimed,
                        "published": result.published,
                        "failed": result.failed,
                    },
                )
            await asyncio.sleep(settings.outbox_poll_interval_seconds)
    finally:
        await broker.close()
        await engine.dispose()


def main() -> None:
    """Configure JSON logging before the first connection attempt."""
    settings = get_settings()
    configure_logging(settings.log_level)
    asyncio.run(run(settings))


if __name__ == "__main__":
    main()
