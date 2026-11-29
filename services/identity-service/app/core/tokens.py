"""Stateless, short-lived DEMO access tokens (signed HS256 JWTs)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import jwt

from app.core.config import Settings

ALGORITHM = "HS256"


def create_access_token(
    subject: str, settings: Settings, *, ttl_seconds: int | None = None
) -> str:
    """Sign a token bound to one identity; TTL is overridable for expiry tests."""
    now = datetime.now(tz=UTC)
    lifetime = (
        settings.access_token_ttl_seconds if ttl_seconds is None else ttl_seconds
    )
    claims = {
        "sub": subject,
        "iat": now,
        "exp": now + timedelta(seconds=lifetime),
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
    }
    return jwt.encode(claims, settings.jwt_secret, algorithm=ALGORITHM)


def decode_access_token(token: str, settings: Settings) -> str | None:
    """Return the subject only when signature, audience, issuer and expiry hold."""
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
    return subject if isinstance(subject, str) and subject else None
