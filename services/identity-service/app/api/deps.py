"""FastAPI dependencies shared by the identity endpoints."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import get_settings
from app.core.tokens import decode_access_token
from app.db.models import Identity

bearer_scheme = HTTPBearer(auto_error=False)

_UNAUTHENTICATED = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="invalid or missing access token",
    headers={"WWW-Authenticate": "Bearer"},
)


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    """Yield one session per request from the application's pool."""
    factory: async_sessionmaker[AsyncSession] = request.app.state.sessionmaker
    async with factory() as session:
        yield session


async def get_current_identity(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> Identity:
    """Resolve a Bearer token to an active DEMO identity, or reject with 401."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise _UNAUTHENTICATED
    subject = decode_access_token(credentials.credentials, get_settings())
    if subject is None:
        raise _UNAUTHENTICATED
    try:
        identity_id = uuid.UUID(subject)
    except ValueError as exc:
        raise _UNAUTHENTICATED from exc
    identity = await session.get(Identity, identity_id)
    if identity is None or not identity.is_active:
        raise _UNAUTHENTICATED
    return identity
