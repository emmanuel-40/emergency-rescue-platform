"""Login endpoint that issues short-lived DEMO access tokens."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_session
from app.core.config import get_settings
from app.core.tokens import create_access_token
from app.schemas.auth import LoginRequest, TokenRead
from app.services.identities import authenticate

router = APIRouter(prefix="/v1/auth", tags=["auth"])


@router.post("/login", response_model=TokenRead)
async def login(
    payload: LoginRequest,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> TokenRead:
    """Exchange valid DEMO credentials for a signed bearer token."""
    identity = await authenticate(session, str(payload.email), payload.password)
    if identity is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="invalid credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )
    settings = get_settings()
    return TokenRead(
        access_token=create_access_token(str(identity.id), settings),
        expires_in=settings.access_token_ttl_seconds,
    )
