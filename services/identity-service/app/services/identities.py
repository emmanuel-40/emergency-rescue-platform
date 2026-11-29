"""Identity registration logic, including Argon2id password hashing."""

from __future__ import annotations

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Identity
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
    except VerifyMismatchError:
        return False


async def create_identity(session: AsyncSession, payload: IdentityCreate) -> Identity:
    """Persist a new DEMO identity; let PostgreSQL arbitrate email uniqueness."""
    identity = Identity(
        email=str(payload.email),
        display_name=payload.display_name,
        password_hash=hash_password(payload.password),
    )
    session.add(identity)
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise EmailAlreadyActiveError from exc
    await session.refresh(identity)
    return identity
