"""Identity registration logic: Argon2id hashing and transactional events."""

from __future__ import annotations

import uuid

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Identity
from app.outbox.events import identity_registered
from app.schemas.identity import IdentityCreate

_hasher = PasswordHasher()


class EmailAlreadyActiveError(Exception):
    """The database's partial unique index rejected a duplicate active email."""


def hash_password(password: str) -> str:
    """Hash with Argon2id using the library's default parameters."""
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    """Constant-time check used by the future login endpoint."""
    try:
        return _hasher.verify(password_hash, password)
    except VerificationError:
        # Also covers malformed stored hashes (e.g. a legacy DEMO row).
        return False


async def create_identity(session: AsyncSession, payload: IdentityCreate) -> Identity:
    """Persist the identity and its event in one transaction (ADR-0008).

    The id and role are assigned here so the event can reference them before
    the INSERT. A uniqueness failure rolls back both rows together.
    """
    identity = Identity(
        id=uuid.uuid4(),
        email=str(payload.email),
        display_name=payload.display_name,
        password_hash=hash_password(payload.password),
        role="citizen",
    )
    session.add(identity)
    session.add(identity_registered(identity))
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise EmailAlreadyActiveError from exc
    await session.refresh(identity)
    return identity


async def authenticate(
    session: AsyncSession, email: str, password: str
) -> Identity | None:
    """Return an active identity only for a valid password; never leak which check failed."""
    identity = await session.scalar(
        select(Identity).where(
            Identity.email == email, Identity.is_active.is_(True)
        )
    )
    if identity is None or not verify_password(identity.password_hash, password):
        return None
    return identity
