"""Authenticated incident intake endpoints, scoped to the token subject."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_actor, get_session
from app.db.models import Incident
from app.schemas.incident import IncidentCreate, IncidentRead

router = APIRouter(prefix="/v1/incidents", tags=["incidents"])


@router.post("", response_model=IncidentRead, status_code=status.HTTP_201_CREATED)
async def create_incident(
    payload: IncidentCreate,
    actor: Annotated[uuid.UUID, Depends(get_current_actor)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> IncidentRead:
    """Store a DEMO report with the opaque identity id from the verified token."""
    incident = Incident(
        reporter_identity_id=actor,
        incident_type=payload.incident_type,
        description=payload.description,
        status="reported",
    )
    session.add(incident)
    await session.commit()
    await session.refresh(incident)
    return IncidentRead.model_validate(incident)


@router.get("", response_model=list[IncidentRead])
async def list_incidents(
    actor: Annotated[uuid.UUID, Depends(get_current_actor)],
    session: Annotated[AsyncSession, Depends(get_session)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[IncidentRead]:
    """Return only the authenticated actor's reports, newest first."""
    result = await session.execute(
        select(Incident)
        .where(Incident.reporter_identity_id == actor)
        .order_by(Incident.created_at.desc(), Incident.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return [IncidentRead.model_validate(row) for row in result.scalars().all()]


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
        select(Incident).where(
            Incident.id == incident_id,
            Incident.reporter_identity_id == actor,
        )
    )
    incident = result.scalar_one_or_none()
    if incident is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="incident not found")
    return IncidentRead.model_validate(incident)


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
        select(Incident)
        .where(
            Incident.id == incident_id,
            Incident.reporter_identity_id == actor,
        )
        .with_for_update()
    )
    incident = result.scalar_one_or_none()
    if incident is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="incident not found")
    if incident.status != "reported":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="incident cannot be cancelled from its current status",
        )

    incident.status = "cancelled"
    await session.commit()
    await session.refresh(incident)
    return IncidentRead.model_validate(incident)
