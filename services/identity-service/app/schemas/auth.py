"""Login request and access-token response models."""

from __future__ import annotations

from pydantic import BaseModel, EmailStr, Field


class LoginRequest(BaseModel):
    """DEMO credentials only; no real identity data is accepted."""

    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class TokenRead(BaseModel):
    """Bearer token plus its lifetime, so clients need no clock math."""

    access_token: str
    token_type: str = "bearer"
    expires_in: int
