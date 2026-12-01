"""Declarative base for the incident-owned database."""

from __future__ import annotations

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Only incident migrations may create or change these tables."""
