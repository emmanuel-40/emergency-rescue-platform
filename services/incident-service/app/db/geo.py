"""Minimal PostGIS SQLAlchemy types for incident-owned location data."""

from __future__ import annotations

from typing import Any

from sqlalchemy.types import UserDefinedType


class GeographyPoint(UserDefinedType[Any]):
    """PostGIS ``geography(Point, 4326)``; distances are measured in meters."""

    cache_ok = True

    def get_col_spec(self, **kw: Any) -> str:
        return "geography(Point, 4326)"


class Geometry(UserDefinedType[Any]):
    """PostGIS ``geometry`` cast target used by ``ST_X``/``ST_Y`` reads."""

    cache_ok = True

    def get_col_spec(self, **kw: Any) -> str:
        return "geometry"
