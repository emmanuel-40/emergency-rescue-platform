"""Token signing and verification contracts, checked without a database."""

from __future__ import annotations

import jwt

from app.core.config import Settings
from app.core.tokens import create_access_token, decode_access_token


def demo_settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "jwt_secret": "unit_test_secret_at_least_32_chars_long",
        "jwt_issuer": "identity-demo",
        "jwt_audience": "emergency-rescue-demo",
        "access_token_ttl_seconds": 900,
    }
    values.update(overrides)
    return Settings(**values)  # type: ignore[arg-type]


def test_token_roundtrip() -> None:
    settings = demo_settings()
    token = create_access_token("11111111-1111-4111-8111-111111111111", settings)
    assert decode_access_token(token, settings) == "11111111-1111-4111-8111-111111111111"


def test_expired_token_rejected() -> None:
    settings = demo_settings()
    token = create_access_token("demo-subject", settings, ttl_seconds=-1)
    assert decode_access_token(token, settings) is None


def test_wrong_secret_rejected() -> None:
    token = create_access_token("demo-subject", demo_settings())
    other = demo_settings(jwt_secret="a_different_demo_secret_1234567890")
    assert decode_access_token(token, other) is None


def test_wrong_audience_rejected() -> None:
    token = create_access_token("demo-subject", demo_settings())
    other = demo_settings(jwt_audience="another-demo-audience")
    assert decode_access_token(token, other) is None


def test_token_without_subject_rejected() -> None:
    settings = demo_settings()
    token = jwt.encode(
        {
            "iat": 1_700_000_000,
            "exp": 1_700_000_900,
            "iss": settings.jwt_issuer,
            "aud": settings.jwt_audience,
        },
        settings.jwt_secret,
        algorithm="HS256",
    )
    assert decode_access_token(token, settings) is None
