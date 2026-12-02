"""Incident verifies identity's wire-format tokens without calling identity."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import jwt

from app.core.config import Settings
from app.core.tokens import ALGORITHM, decode_actor_token


def make_token(
    settings: Settings,
    subject: str,
    *,
    issuer: str | None = None,
    audience: str | None = None,
    ttl_seconds: int = 900,
    secret: str | None = None,
) -> str:
    now = datetime.now(tz=UTC)
    claims = {
        "sub": subject,
        "iat": now,
        "exp": now + timedelta(seconds=ttl_seconds),
        "iss": issuer or settings.jwt_issuer,
        "aud": audience or settings.jwt_audience,
    }
    return jwt.encode(claims, secret or settings.jwt_secret, algorithm=ALGORITHM)


def test_valid_token_returns_subject() -> None:
    settings = Settings()
    subject = uuid.uuid4()
    decoded = decode_actor_token(make_token(settings, str(subject)), settings)
    assert decoded == subject


def test_expired_token_is_rejected() -> None:
    settings = Settings()
    token = make_token(settings, str(uuid.uuid4()), ttl_seconds=-1)
    assert decode_actor_token(token, settings) is None


def test_wrong_issuer_or_audience_is_rejected() -> None:
    settings = Settings()
    subject = str(uuid.uuid4())
    wrong_issuer = make_token(settings, subject, issuer="other")
    wrong_audience = make_token(settings, subject, audience="other")
    assert decode_actor_token(wrong_issuer, settings) is None
    assert decode_actor_token(wrong_audience, settings) is None


def test_forged_signature_is_rejected() -> None:
    settings = Settings()
    token = make_token(
        settings, str(uuid.uuid4()), secret="a_different_demo_secret_1234567890"
    )
    assert decode_actor_token(token, settings) is None


def test_non_uuid_subject_is_rejected() -> None:
    settings = Settings()
    assert decode_actor_token(make_token(settings, "not-a-uuid"), settings) is None
