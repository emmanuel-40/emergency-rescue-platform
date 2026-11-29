"""Declarative base for identity-owned tables."""

from __future__ import annotations

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Only the identity service may define tables on this metadata."""
