"""Verify identity-issued access tokens without calling identity at runtime.

The token is a wire contract: HS256, signed with the same DEMO-only secret,
carrying the identity UUID in ``sub`` and the fixed issuer/audience from
ADR-0007. Incident duplicates the verifier instead of importing identity's
code, so the services stay independently deployable. See ADR-0015.
"""

from __future__ import annotations

import uuid

import jwt

from app.core.config import Settings

ALGORITHM = "HS256"


def decode_actor_token(token: str, settings: Settings) -> uuid.UUID | None:
    """Return the acting identity id only for a valid, unexpired token."""
    try:
        claims = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=[ALGORITHM],
            audience=settings.jwt_audience,
            issuer=settings.jwt_issuer,
            options={"require": ["sub", "iat", "exp", "iss", "aud"]},
        )
    except (jwt.PyJWTError, ValueError):
        return None
    subject = claims.get("sub")
    if not isinstance(subject, str) or not subject:
        return None
    try:
        return uuid.UUID(subject)
    except ValueError:
        return None
