"""Integration: owner invitations, invitee acceptance and manager decisions."""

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
from app.db.models import (
    OnboardingDecision,
    Organization,
    OrganizationInvitation,
    OrganizationMember,
    Resident,
)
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


def _cleanup(
    ids: list[uuid.UUID], owner_id: uuid.UUID, manager_id: uuid.UUID, outsider_id: uuid.UUID
) -> None:
    async def run() -> None:
        settings = Settings()
        engine = build_engine(settings)
        factory = build_sessionmaker(engine)
        try:
            async with factory() as session:
                organizations = (
                    await session.execute(
                        select(Organization).where(
                            Organization.owner_identity_id == owner_id
                        )
                    )
                ).scalars().all()
                organization_ids = [row.id for row in organizations]
                assert len(organization_ids) == 1

                invitations = (
                    await session.execute(
                        select(OrganizationInvitation).where(
                            OrganizationInvitation.organization_id.in_(organization_ids)
                        )
                    )
                ).scalars().all()
                assert len(invitations) == 2
                assert all(row.status == "accepted" for row in invitations)

                members = (
                    await session.execute(
                        select(OrganizationMember).where(
                            OrganizationMember.organization_id.in_(organization_ids)
                        )
                    )
                ).scalars().all()
                roles = {(row.identity_id, row.role) for row in members}
                assert (owner_id, "owner") in roles
                assert (manager_id, "manager") in roles
                assert (outsider_id, "manager") in roles

                decisions = (
                    await session.execute(
                        select(OnboardingDecision).where(
                            OnboardingDecision.organization_id.in_(organization_ids)
                        )
                    )
                ).scalars().all()
                assert len(decisions) == 1
                assert decisions[0].actor_identity_id == manager_id
                assert decisions[0].to_status == "onboarded"

                await session.execute(
                    delete(OnboardingDecision).where(
                        OnboardingDecision.organization_id.in_(organization_ids)
                    )
                )
                await session.execute(
                    delete(OrganizationInvitation).where(
                        OrganizationInvitation.organization_id.in_(organization_ids)
                    )
                )
                await session.execute(
                    delete(OrganizationMember).where(
                        OrganizationMember.organization_id.in_(organization_ids)
                    )
                )
                # Circular FKs: decisions, invitations and members all point
                # back to residents and organizations. Break the resident link
                # before deleting the organization.
                await session.execute(
                    update(Resident)
                    .where(Resident.organization_id.in_(organization_ids))
                    .values(organization_id=None)
                )
                await session.execute(
                    delete(Organization).where(
                        Organization.id.in_(organization_ids)
                    )
                )
                await session.execute(
                    delete(Resident).where(Resident.identity_id.in_(ids))
                )
                await session.commit()
        finally:
            await engine.dispose()

    asyncio.run(run())


def test_owner_invites_and_manager_decides() -> None:
    settings = Settings()
    owner_id, manager_id, outsider_id, target_id = (
        uuid.uuid4(),
        uuid.uuid4(),
        uuid.uuid4(),
        uuid.uuid4(),
    )
    ids = [owner_id, manager_id, outsider_id, target_id]
    _seed(ids)
    try:
        with TestClient(app) as client:
            owner_headers = {"Authorization": f"Bearer {_token(settings, owner_id)}"}
            manager_headers = {
                "Authorization": f"Bearer {_token(settings, manager_id)}"
            }
            outsider_headers = {
                "Authorization": f"Bearer {_token(settings, outsider_id)}"
            }
            target_headers = {"Authorization": f"Bearer {_token(settings, target_id)}"}

            created = client.post(
                "/v1/organizations",
                json={"display_name": "DEMO Team Org"},
                headers=owner_headers,
            )
            assert created.status_code == 201
            organization_id = created.json()["id"]

            invite_url = f"/v1/organizations/{organization_id}/invitations"
            manager_payload = {"identity_id": str(manager_id)}
            assert client.post(invite_url, json=manager_payload).status_code == 401
            assert (
                client.post(
                    invite_url, json=manager_payload, headers=outsider_headers
                ).status_code
                == 403
            )

            invited = client.post(
                invite_url, json=manager_payload, headers=owner_headers
            )
            assert invited.status_code == 201
            invitation_id = invited.json()["id"]
            assert invited.json()["status"] == "pending"
            assert (
                client.post(
                    invite_url, json=manager_payload, headers=owner_headers
                ).status_code
                == 409
            )

            decision_url = f"/v1/residents/{target_id}/onboarding"
            decision_payload = {
                "organization_id": organization_id,
                "status": "onboarded",
                "reason": "DEMO manager decision",
            }
            assert (
                client.post(
                    decision_url, json=decision_payload, headers=manager_headers
                ).status_code
                == 403
            )
            members_url = f"/v1/organizations/{organization_id}/members"
            assert client.get(members_url, headers=target_headers).status_code == 403

            accept_url = f"/v1/invitations/{invitation_id}/accept"
            assert client.post(accept_url, headers=outsider_headers).status_code == 403
            accepted = client.post(accept_url, headers=manager_headers)
            assert accepted.status_code == 200
            assert accepted.json()["role"] == "manager"
            assert (
                client.post(accept_url, headers=manager_headers).status_code == 409
            )

            members = client.get(members_url, headers=manager_headers)
            assert members.status_code == 200
            roles = {(row["identity_id"], row["role"]) for row in members.json()}
            assert (str(owner_id), "owner") in roles
            assert (str(manager_id), "manager") in roles

            invitations = client.get(invite_url, headers=manager_headers)
            assert invitations.status_code == 200
            assert invitations.json()[0]["status"] == "accepted"

            decided = client.post(
                decision_url, json=decision_payload, headers=manager_headers
            )
            assert decided.status_code == 200
            assert decided.json()["onboarding_status"] == "onboarded"

            outsider_payload = {"identity_id": str(outsider_id)}
            assert (
                client.post(invite_url, json=outsider_payload, headers=manager_headers)
                .status_code
                == 403
            )
            second = client.post(
                invite_url, json=outsider_payload, headers=owner_headers
            )
            assert second.status_code == 201
            second_id = second.json()["id"]

            revoke_url = f"/v1/invitations/{second_id}/revoke"
            assert client.post(revoke_url, headers=outsider_headers).status_code == 403
            revoked = client.post(revoke_url, headers=owner_headers)
            assert revoked.status_code == 200
            assert revoked.json()["status"] == "revoked"

            reissued = client.post(
                invite_url, json=outsider_payload, headers=owner_headers
            )
            assert reissued.status_code == 201
            assert reissued.json()["id"] == second_id
            assert reissued.json()["status"] == "pending"
            assert (
                client.post(
                    f"/v1/invitations/{second_id}/accept", headers=outsider_headers
                ).status_code
                == 200
            )

            final_invitations = client.get(invite_url, headers=owner_headers)
            assert final_invitations.status_code == 200
            assert len(final_invitations.json()) == 2
            assert all(
                row["status"] == "accepted" for row in final_invitations.json()
            )
    finally:
        _cleanup(ids, owner_id, manager_id, outsider_id)
