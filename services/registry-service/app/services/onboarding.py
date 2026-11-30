"""Registry-owned onboarding state machine and transactions.

Only the owner of an organization can decide on a resident. The decision and
its audit row commit together, and the resident row is locked with FOR UPDATE
so two concurrent decisions cannot both win. See ADR-0012.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.models import OnboardingDecision, Organization, Resident

PENDING = "pending"
ONBOARDED = "onboarded"
REJECTED = "rejected"

ALLOWED_TRANSITIONS: dict[str, frozenset[str]] = {
    PENDING: frozenset({ONBOARDED, REJECTED}),
    ONBOARDED: frozenset(),
    REJECTED: frozenset(),
}


class OnboardingError(Exception):
    """Base for service failures that the API maps to an HTTP status."""


class UnknownActor(OnboardingError):
    """The token subject has no resident projection in this registry."""


class UnknownResident(OnboardingError):
    """The target resident has never been projected from identity."""


class UnknownOrganization(OnboardingError):
    """The referenced organization does not exist."""


class NotOrganizationOwner(OnboardingError):
    """The acting identity does not own the referenced organization."""


class AlreadyHasOrganization(OnboardingError):
    """This owner already created their one DEMO organization."""


class InvalidTransition(OnboardingError):
    """The resident is not in a state that allows this decision."""


def can_transition(current: str, target: str) -> bool:
    """Return True only for an explicit, forward onboarding transition."""
    return target in ALLOWED_TRANSITIONS.get(current, frozenset())


async def create_organization(
    factory: async_sessionmaker[AsyncSession], actor: uuid.UUID, display_name: str
) -> Organization:
    """Create one organization owned by an already-projected resident."""
    async with factory() as session:
        owner = await session.get(Resident, actor)
        if owner is None:
            raise UnknownActor
        existing = (
            await session.execute(
                select(Organization).where(Organization.owner_identity_id == actor)
            )
        ).scalar_one_or_none()
        if existing is not None:
            raise AlreadyHasOrganization
        organization = Organization(display_name=display_name, owner_identity_id=actor)
        session.add(organization)
        await session.commit()
        await session.refresh(organization)
        return organization


async def list_organizations(
    factory: async_sessionmaker[AsyncSession],
) -> list[Organization]:
    """List DEMO organizations, oldest first."""
    async with factory() as session:
        rows = (
            await session.execute(select(Organization).order_by(Organization.created_at))
        ).scalars().all()
        return list(rows)


async def decide(
    factory: async_sessionmaker[AsyncSession],
    actor: uuid.UUID,
    resident_id: uuid.UUID,
    organization_id: uuid.UUID,
    target: str,
    reason: str | None,
) -> Resident:
    """Apply one authorized decision and record it in the same transaction."""
    async with factory() as session:
        organization = await session.get(Organization, organization_id)
        if organization is None:
            raise UnknownOrganization
        if organization.owner_identity_id != actor:
            raise NotOrganizationOwner

        resident = (
            await session.execute(
                select(Resident)
                .where(Resident.identity_id == resident_id)
                .with_for_update()
            )
        ).scalar_one_or_none()
        if resident is None:
            raise UnknownResident
        if not can_transition(resident.onboarding_status, target):
            raise InvalidTransition

        from_status = resident.onboarding_status
        resident.onboarding_status = target
        resident.organization_id = organization.id
        resident.onboarding_decided_at = datetime.now(tz=UTC)
        session.add(
            OnboardingDecision(
                resident_identity_id=resident.identity_id,
                organization_id=organization.id,
                actor_identity_id=actor,
                from_status=from_status,
                to_status=target,
                reason=reason,
            )
        )
        await session.commit()
        await session.refresh(resident)
        return resident
