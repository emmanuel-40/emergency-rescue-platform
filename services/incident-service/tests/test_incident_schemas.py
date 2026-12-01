"""Request validation for DEMO incident reports."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.schemas.incident import IncidentCreate


def test_create_accepts_demo_payload() -> None:
    payload = IncidentCreate(
        incident_type="fire", description="DEMO smoke incident near the station"
    )
    assert payload.incident_type == "fire"
    assert payload.description.startswith("DEMO")


def test_create_rejects_unknown_type() -> None:
    with pytest.raises(ValidationError):
        IncidentCreate(incident_type="volcano", description="DEMO smoke incident")


def test_create_rejects_short_description() -> None:
    with pytest.raises(ValidationError):
        IncidentCreate(incident_type="medical", description="too short")
