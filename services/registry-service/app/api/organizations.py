"""Organization ownership endpoints, scoped to the verified token subject."""

from __future__ import annotations

import uuid
from typing import Annotated, cast

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.deps import get_current_actor
from app.schemas.organization import OrganizationCreate, OrganizationRead
from app.services.onboarding import (
    AlreadyHasOrganization,
    UnknownActor,
    create_organization,
    list_organizations,
)

router = APIRouter(prefix="/v1/organizations", tags=["organizations"])


def _factory(request: Request) -> async_sessionmaker[AsyncSession]:
    return cast(async_sessionmaker[AsyncSession], request.app.state.sessionmaker)


@router.post("", response_model=OrganizationRead, status_code=status.HTTP_201_CREATED)
async def create(
    payload: OrganizationCreate,
    request: Request,
    actor: Annotated[uuid.UUID, Depends(get_current_actor)],
) -> OrganizationRead:
    """Let a projected resident own one DEMO organization."""
    try:
        organization = await create_organization(
            _factory(request), actor, payload.display_name
        )
    except UnknownActor as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="actor is not a resident"
        ) from exc
    except AlreadyHasOrganization as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="actor already owns an organization",
        ) from exc
    return OrganizationRead.model_validate(organization)


@router.get("", response_model=list[OrganizationRead])
async def list_all(request: Request) -> list[OrganizationRead]:
    """List DEMO organizations for verification; no credentials are exposed."""
    rows = await list_organizations(_factory(request))
    return [OrganizationRead.model_validate(row) for row in rows]
