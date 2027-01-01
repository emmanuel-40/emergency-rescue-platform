"""Authenticated incident intake endpoints, scoped to the token subject."""

from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, insert, select
from sqlalchemy.engine import Row
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_actor, get_session
from app.core.config import Settings, get_settings
from app.db.geo import GeographyPoint, Geometry
from app.db.models import Incident, IncidentStatusEvent
from app.outbox.events import (
    INCIDENT_CANCELLED,
    INCIDENT_REPORTED,
    INCIDENT_RESOLVED,
    INCIDENT_TRIAGED,
    incident_status_changed,
)
from app.schemas.incident import IncidentCreate, IncidentRead, IncidentStatusEventRead

router = APIRouter(prefix="/v1/incidents", tags=["incidents"])

# Read coordinates via PostGIS instead of binding raw geography values.
LATITUDE = func.ST_Y(Incident.location.cast(Geometry)).label("latitude")
LONGITUDE = func.ST_X(Incident.location.cast(Geometry)).label("longitude")
INCIDENT_SELECT = select(Incident, LATITUDE, LONGITUDE)


async def get_dispatcher_actor(
    actor: Annotated[uuid.UUID, Depends(get_current_actor)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> uuid.UUID:
    """Allow only configured DEMO dispatcher identities (no JWT role claim)."""
    if actor not in settings.dispatcher_ids:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="dispatcher access required",
        )
    return actor


def _incident_read(row: Row[Any]) -> IncidentRead:
    """Build the public view from an incident row and its PostGIS coordinates."""
    return IncidentRead.model_validate(
        {
            "id": row[0].id,
            "reporter_identity_id": row[0].reporter_identity_id,
            "incident_type": row[0].incident_type,
            "description": row[0].description,
            "status": row[0].status,
            "created_at": row[0].created_at,
            "latitude": row.latitude,
            "longitude": row.longitude,
        }
    )


@router.post("", response_model=IncidentRead, status_code=status.HTTP_201_CREATED)
async def create_incident(
    payload: IncidentCreate,
    actor: Annotated[uuid.UUID, Depends(get_current_actor)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> IncidentRead:
    """Store a DEMO report with the opaque identity id from the verified token."""
    values: dict[str, Any] = {
        "reporter_identity_id": actor,
        "incident_type": payload.incident_type,
        "description": payload.description,
        "status": "reported",
    }
    if payload.latitude is not None and payload.longitude is not None:
        values["location"] = func.ST_SetSRID(
            func.ST_MakePoint(payload.longitude, payload.latitude), 4326
        ).cast(GeographyPoint())

    incident_id = (
        await session.execute(insert(Incident).values(**values).returning(Incident.id))
    ).scalar_one()
    session.add(
        IncidentStatusEvent(
            incident_id=incident_id,
            actor_identity_id=actor,
            from_status=None,
            to_status="reported",
        )
    )
    session.add(
        incident_status_changed(
            event_type=INCIDENT_REPORTED,
            incident_id=incident_id,
            actor_identity_id=actor,
            status="reported",
        )
    )
    row = (await session.execute(INCIDENT_SELECT.where(Incident.id == incident_id))).one()
    await session.commit()
    return _incident_read(row)


@router.get("", response_model=list[IncidentRead])
async def list_incidents(
    actor: Annotated[uuid.UUID, Depends(get_current_actor)],
    session: Annotated[AsyncSession, Depends(get_session)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[IncidentRead]:
    """Return only the authenticated actor's reports, newest first."""
    result = await session.execute(
        INCIDENT_SELECT.where(Incident.reporter_identity_id == actor)
        .order_by(Incident.created_at.desc(), Incident.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return [_incident_read(row) for row in result.all()]


@router.get("/dispatch/queue", response_model=list[IncidentRead])
async def list_dispatch_queue(
    _dispatcher: Annotated[uuid.UUID, Depends(get_dispatcher_actor)],
    session: Annotated[AsyncSession, Depends(get_session)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[IncidentRead]:
    """Return DEMO dispatch queue for configured dispatcher identities only."""
    result = await session.execute(
        INCIDENT_SELECT.order_by(Incident.created_at.desc(), Incident.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return [_incident_read(row) for row in result.all()]


@router.get("/{incident_id}", response_model=IncidentRead)
async def get_incident(
    incident_id: uuid.UUID,
    actor: Annotated[uuid.UUID, Depends(get_current_actor)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> IncidentRead:
    """Return one report only when it belongs to the authenticated actor.

    Missing and not-owned IDs return the same 404 so callers cannot probe for
    the existence of other actors' reports.
    """
    result = await session.execute(
        INCIDENT_SELECT.where(
            Incident.id == incident_id,
            Incident.reporter_identity_id == actor,
        )
    )
    row = result.one_or_none()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="incident not found")
    return _incident_read(row)


@router.post("/{incident_id}/triage", response_model=IncidentRead)
async def triage_incident(
    incident_id: uuid.UUID,
    dispatcher: Annotated[uuid.UUID, Depends(get_dispatcher_actor)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> IncidentRead:
    """Move a reported incident to triaged; dispatcher-only, atomic + audited."""
    result = await session.execute(
        INCIDENT_SELECT.where(Incident.id == incident_id).with_for_update()
    )
    row = result.one_or_none()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="incident not found")
    incident = row[0]
    if incident.status != "reported":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="incident cannot be triaged from its current status",
        )

    incident.status = "triaged"
    session.add(
        IncidentStatusEvent(
            incident_id=incident.id,
            actor_identity_id=dispatcher,
            from_status="reported",
            to_status="triaged",
        )
    )
    session.add(
        incident_status_changed(
            event_type=INCIDENT_TRIAGED,
            incident_id=incident.id,
            actor_identity_id=dispatcher,
            status="triaged",
        )
    )
    await session.commit()
    await session.refresh(incident)
    return _incident_read(row)


@router.post("/{incident_id}/resolve", response_model=IncidentRead)
async def resolve_incident(
    incident_id: uuid.UUID,
    dispatcher: Annotated[uuid.UUID, Depends(get_dispatcher_actor)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> IncidentRead:
    """Move a triaged incident to resolved; dispatcher-only, atomic + audited."""
    result = await session.execute(
        INCIDENT_SELECT.where(Incident.id == incident_id).with_for_update()
    )
    row = result.one_or_none()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="incident not found")
    incident = row[0]
    if incident.status != "triaged":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="incident cannot be resolved from its current status",
        )

    incident.status = "resolved"
    session.add(
        IncidentStatusEvent(
            incident_id=incident.id,
            actor_identity_id=dispatcher,
            from_status="triaged",
            to_status="resolved",
        )
    )
    session.add(
        incident_status_changed(
            event_type=INCIDENT_RESOLVED,
            incident_id=incident.id,
            actor_identity_id=dispatcher,
            status="resolved",
        )
    )
    await session.commit()
    await session.refresh(incident)
    return _incident_read(row)


@router.post("/{incident_id}/cancel", response_model=IncidentRead)
async def cancel_incident(
    incident_id: uuid.UUID,
    actor: Annotated[uuid.UUID, Depends(get_current_actor)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> IncidentRead:
    """Cancel a reported incident owned by the authenticated actor.

    Missing and not-owned IDs return the same 404 to avoid existence leaks.
    Only a ``reported`` incident can be cancelled by its reporter; other states
    return 409 so clients see an explicit transition conflict.
    """
    result = await session.execute(
        INCIDENT_SELECT.where(
            Incident.id == incident_id,
            Incident.reporter_identity_id == actor,
        ).with_for_update()
    )
    row = result.one_or_none()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="incident not found")
    incident = row[0]
    if incident.status != "reported":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="incident cannot be cancelled from its current status",
        )

    incident.status = "cancelled"
    session.add(
        IncidentStatusEvent(
            incident_id=incident.id,
            actor_identity_id=actor,
            from_status="reported",
            to_status="cancelled",
        )
    )
    session.add(
        incident_status_changed(
            event_type=INCIDENT_CANCELLED,
            incident_id=incident.id,
            actor_identity_id=actor,
            status="cancelled",
        )
    )
    await session.commit()
    await session.refresh(incident)
    return _incident_read(row)


@router.get("/{incident_id}/events", response_model=list[IncidentStatusEventRead])
async def list_incident_events(
    incident_id: uuid.UUID,
    actor: Annotated[uuid.UUID, Depends(get_current_actor)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> list[IncidentStatusEventRead]:
    """Return the status audit trail for an actor-owned incident.

    Missing and not-owned IDs return the same 404 to avoid existence leaks.
    """
    incident = (
        await session.execute(
            select(Incident.id).where(
                Incident.id == incident_id,
                Incident.reporter_identity_id == actor,
            )
        )
    ).scalar_one_or_none()
    if incident is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="incident not found")

    result = await session.execute(
        select(IncidentStatusEvent)
        .where(IncidentStatusEvent.incident_id == incident_id)
        .order_by(IncidentStatusEvent.created_at.asc(), IncidentStatusEvent.id.asc())
    )
    return [IncidentStatusEventRead.model_validate(row) for row in result.scalars().all()]
