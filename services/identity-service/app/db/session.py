"""Async SQLAlchemy engine and session factory for the identity database."""

from __future__ import annotations

from sqlalchemy.engine import URL, make_url
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import Settings


def database_url(settings: Settings) -> URL:
    """Turn the driver-agnostic DSN into an asyncpg SQLAlchemy URL.

    Config keeps ``postgresql://`` so the asyncpg readiness probe can use the
    same value; only the ORM layer adds the SQLAlchemy driver.
    """
    return make_url(settings.database_url).set(drivername="postgresql+asyncpg")


def build_engine(settings: Settings) -> AsyncEngine:
    """Create the process engine; Alembic, not create_all, owns the schema."""
    return create_async_engine(database_url(settings), pool_pre_ping=True)


def build_sessionmaker(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
