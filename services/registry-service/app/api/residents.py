"""Read-only view of registry's local identity projection."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_session
from app.db.models import Resident
from app.schemas.resident import ResidentRead

router = APIRouter(prefix="/v1/residents", tags=["residents"])


@router.get("", response_model=list[ResidentRead])
async def list_residents(
    session: Annotated[AsyncSession, Depends(get_session)],
) -> list[ResidentRead]:
    """List DEMO residents observed from identity events, newest first."""
    rows = (
        await session.execute(
            select(Resident).order_by(Resident.observed_at.desc())
        )
    ).scalars().all()
    return [ResidentRead.model_validate(row) for row in rows]
