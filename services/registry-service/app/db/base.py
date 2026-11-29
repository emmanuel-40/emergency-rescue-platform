"""Declarative base for the registry-owned database."""

from __future__ import annotations

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Only registry migrations may create or change these tables."""
