"""Identity registration endpoint."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_session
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
