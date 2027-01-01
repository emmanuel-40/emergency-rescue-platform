"""Read-only projection endpoints (DEMO/debug visibility)."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_session
from app.db.models import DispatchIncidentProjection

router = APIRouter(prefix="/v1/dispatch/incidents", tags=["dispatch"])


class DispatchIncidentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    incident_id: uuid.UUID
    status: str
    reporter_identity_id: uuid.UUID | None
    last_event_id: uuid.UUID
    last_event_type: str


@router.get("/{incident_id}", response_model=DispatchIncidentRead)
async def get_projection(
    incident_id: uuid.UUID,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> DispatchIncidentProjection:
    row = (
        await session.execute(
            select(DispatchIncidentProjection).where(
                DispatchIncidentProjection.incident_id == incident_id
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="projection not found")
    return row
