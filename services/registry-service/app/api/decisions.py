"""Onboarding decisions made by the owner of an organization."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.api.deps import get_current_actor
from app.schemas.decision import DecisionCreate
from app.schemas.resident import ResidentRead
from app.services.onboarding import (
    InvalidTransition,
    NotOrganizationMember,
    NotOrganizationOwner,
    UnknownOrganization,
    UnknownResident,
    decide,
)

router = APIRouter(prefix="/v1/residents", tags=["onboarding"])


@router.post("/{identity_id}/onboarding", response_model=ResidentRead)
async def decide_onboarding(
    identity_id: uuid.UUID,
    payload: DecisionCreate,
    request: Request,
    actor: Annotated[uuid.UUID, Depends(get_current_actor)],
) -> ResidentRead:
    """Move a pending resident to onboarded or rejected, with an audit row."""
    try:
        resident = await decide(
            request.app.state.sessionmaker,
            actor,
            identity_id,
            payload.organization_id,
            payload.status,
            payload.reason,
        )
    except UnknownOrganization as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="unknown organization"
        ) from exc
    except (NotOrganizationOwner, NotOrganizationMember) as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="not an owner or manager of this organization",
        ) from exc
    except UnknownResident as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="unknown resident"
        ) from exc
    except InvalidTransition as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="resident is not pending",
        ) from exc
    return ResidentRead.model_validate(resident)
