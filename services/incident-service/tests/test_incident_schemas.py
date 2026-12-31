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


def test_create_accepts_valid_location_or_none() -> None:
    with_location = IncidentCreate(
        incident_type="fire",
        description="DEMO smoke incident with coordinates",
        latitude=51.5074,
        longitude=-0.1278,
    )
    assert (with_location.latitude, with_location.longitude) == (51.5074, -0.1278)

    without_location = IncidentCreate(
        incident_type="fire", description="DEMO smoke incident without coordinates"
    )
    assert (without_location.latitude, without_location.longitude) == (None, None)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"latitude": 51.5},
        {"longitude": -0.1},
        {"latitude": 91.0, "longitude": 0.0},
        {"latitude": 0.0, "longitude": -181.0},
    ],
)
def test_create_rejects_invalid_location(kwargs: dict[str, float]) -> None:
    with pytest.raises(ValidationError):
        IncidentCreate(
            incident_type="fire",
            description="DEMO smoke incident",
            **kwargs,
        )
