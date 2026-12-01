"""Integration: owner-only onboarding decisions with a matching audit row."""

from __future__ import annotations

import asyncio
import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select, update

from app.core.config import Settings
from app.core.tokens import ALGORITHM
from app.db.models import OnboardingDecision, Organization, OrganizationMember, Resident
from app.db.session import build_engine, build_sessionmaker
from app.main import app

pytestmark = pytest.mark.integration


def _token(settings: Settings, subject: uuid.UUID) -> str:
    now = datetime.now(tz=UTC)
    claims = {
        "sub": str(subject),
        "iat": now,
        "exp": now + timedelta(seconds=900),
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
    }
    return jwt.encode(claims, settings.jwt_secret, algorithm=ALGORITHM)


def _seed(ids: list[uuid.UUID]) -> None:
    async def run() -> None:
        settings = Settings()
        engine = build_engine(settings)
        factory = build_sessionmaker(engine)
        try:
            async with factory() as session:
                for identity_id in ids:
                    session.add(
                        Resident(
                            identity_id=identity_id,
                            source_event_id=uuid.uuid4(),
                            role="citizen",
                            observed_at=datetime.now(tz=UTC),
                        )
                    )
                await session.commit()
        finally:
            await engine.dispose()

    asyncio.run(run())


def _cleanup(ids: list[uuid.UUID], owner_id: uuid.UUID) -> None:
    async def run() -> None:
        settings = Settings()
        engine = build_engine(settings)
        factory = build_sessionmaker(engine)
        try:
            async with factory() as session:
                decisions = (
                    await session.execute(
                        select(OnboardingDecision).where(
                            OnboardingDecision.resident_identity_id.in_(ids)
                        )
                    )
                ).scalars().all()
                assert len(decisions) == 1
                assert decisions[0].from_status == "pending"
                assert decisions[0].to_status == "onboarded"
                assert decisions[0].actor_identity_id == owner_id
                await session.execute(
                    delete(OnboardingDecision).where(
                        OnboardingDecision.resident_identity_id.in_(ids)
                    )
                )
                # Since ADR-0013, creating an organization also writes its
                # owner membership; remove it before the organization row.
                await session.execute(
                    delete(OrganizationMember).where(
                        OrganizationMember.organization_id.in_(
                            select(Organization.id).where(
                                Organization.owner_identity_id == owner_id
                            )
                        )
                    )
                )
                # Circular FKs: decisions -> residents <-> organizations.
                # Break the resident -> organization link before deleting orgs.
                await session.execute(
                    update(Resident)
                    .where(Resident.identity_id.in_(ids))
                    .values(organization_id=None)
                )
                await session.execute(
                    delete(Organization).where(
                        Organization.owner_identity_id == owner_id
                    )
                )
                await session.execute(
                    delete(Resident).where(Resident.identity_id.in_(ids))
                )
                await session.commit()
        finally:
            await engine.dispose()

    asyncio.run(run())


def test_owner_decides_and_audit_is_written() -> None:
    settings = Settings()
    owner_id, other_id, target_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    ids = [owner_id, other_id, target_id]
    _seed(ids)
    try:
        with TestClient(app) as client:
            unauthenticated = client.post(
                "/v1/organizations", json={"display_name": "DEMO Org"}
            )
            assert unauthenticated.status_code == 401

            owner_headers = {"Authorization": f"Bearer {_token(settings, owner_id)}"}
            other_headers = {"Authorization": f"Bearer {_token(settings, other_id)}"}
            created = client.post(
                "/v1/organizations",
                json={"display_name": "DEMO Rescue Org"},
                headers=owner_headers,
            )
            assert created.status_code == 201
            organization_id = created.json()["id"]

            url = f"/v1/residents/{target_id}/onboarding"
            payload = {
                "organization_id": organization_id,
                "status": "onboarded",
                "reason": "DEMO verification",
            }
            assert client.post(url, json=payload, headers=other_headers).status_code == 403

            decided = client.post(url, json=payload, headers=owner_headers)
            assert decided.status_code == 200
            assert decided.json()["onboarding_status"] == "onboarded"
            assert decided.json()["organization_id"] == organization_id
            assert decided.json()["onboarding_decided_at"] is not None

            assert (
                client.post(url, json=payload, headers=owner_headers).status_code == 409
            )
            rejected = {**payload, "status": "rejected"}
            assert (
                client.post(url, json=rejected, headers=owner_headers).status_code == 409
            )
            unknown_url = f"/v1/residents/{uuid.uuid4()}/onboarding"
            assert (
                client.post(unknown_url, json=payload, headers=owner_headers).status_code
                == 404
            )

            assert client.get("/v1/organizations").status_code == 200
            residents = client.get("/v1/residents").json()
            target = next(
                row for row in residents if row["identity_id"] == str(target_id)
            )
            assert target["onboarding_status"] == "onboarded"
            assert "email" not in target
    finally:
        _cleanup(ids, owner_id)
