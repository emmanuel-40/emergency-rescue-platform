"""Identity registration and current-identity endpoints."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_identity, get_session
from app.db.models import Identity
from app.schemas.identity import IdentityCreate, IdentityRead
from app.services.identities import EmailAlreadyActiveError, create_identity

router = APIRouter(prefix="/v1/identities", tags=["identities"])


@router.post("", response_model=IdentityRead, status_code=status.HTTP_201_CREATED)
async def register(
    payload: IdentityCreate,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> IdentityRead | JSONResponse:
    """Create a DEMO identity and return its public representation."""
    try:
        identity = await create_identity(session, payload)
    except EmailAlreadyActiveError:
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content={"detail": "email already used by an active identity"},
        )
    return IdentityRead.model_validate(identity)


@router.get("/me", response_model=IdentityRead)
async def read_me(
    identity: Annotated[Identity, Depends(get_current_identity)],
) -> IdentityRead:
    """Return the identity behind a valid bearer token."""
    return IdentityRead.model_validate(identity)
