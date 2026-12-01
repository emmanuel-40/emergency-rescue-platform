"""Registry-owned onboarding and organization membership transactions.

An owner or an accepted manager can decide on a resident. The decision and its
audit row commit together, and the resident row is locked with FOR UPDATE so
two concurrent decisions cannot both win. Invitations are accepted by the
invited identity's own token. See ADR-0012 and ADR-0013.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.models import (
    OnboardingDecision,
    Organization,
    OrganizationInvitation,
    OrganizationMember,
    Resident,
)

PENDING = "pending"
ONBOARDED = "onboarded"
REJECTED = "rejected"
OWNER = "owner"
MANAGER = "manager"
INVITATION_PENDING = "pending"
INVITATION_ACCEPTED = "accepted"
INVITATION_REVOKED = "revoked"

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


class NotOrganizationMember(OnboardingError):
    """The actor is neither the owner nor a manager of the organization."""


class AlreadyInvited(OnboardingError):
    """This resident already has an invitation or membership for the org."""


class NotInvitee(OnboardingError):
    """The acting identity is not the one invited."""


class InvitationNotPending(OnboardingError):
    """The invitation was already accepted or revoked."""


class UnknownInvitation(OnboardingError):
    """The referenced invitation does not exist."""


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
        organization = Organization(
            id=uuid.uuid4(), display_name=display_name, owner_identity_id=actor
        )
        session.add(organization)
        # A new organization gets the same owner membership that the 0003
        # migration backfills for organizations created by step 11.
        session.add(
            OrganizationMember(
                organization_id=organization.id,
                identity_id=actor,
                role=OWNER,
            )
        )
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


async def _require_org_actor(
    session: AsyncSession, organization: Organization, actor: uuid.UUID
) -> None:
    """Authorize an owner or an accepted manager for this organization."""
    if organization.owner_identity_id == actor:
        return
    membership = await session.get(
        OrganizationMember, (organization.id, actor)
    )
    if membership is None or membership.role != MANAGER:
        raise NotOrganizationMember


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
        await _require_org_actor(session, organization, actor)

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


async def invite_manager(
    factory: async_sessionmaker[AsyncSession],
    actor: uuid.UUID,
    organization_id: uuid.UUID,
    invitee_id: uuid.UUID,
) -> OrganizationInvitation:
    """Only an owner invites a projected resident to become a manager."""
    async with factory() as session:
        # Serialize invitations for one organization: two concurrent requests
        # cannot both pass the duplicate check and race on the unique index.
        organization = (
            await session.execute(
                select(Organization)
                .where(Organization.id == organization_id)
                .with_for_update()
            )
        ).scalar_one_or_none()
        if organization is None:
            raise UnknownOrganization
        if organization.owner_identity_id != actor:
            raise NotOrganizationOwner
        if await session.get(Resident, invitee_id) is None:
            raise UnknownResident
        if await session.get(OrganizationMember, (organization_id, invitee_id)):
            raise AlreadyInvited
        existing = (
            await session.execute(
                select(OrganizationInvitation).where(
                    OrganizationInvitation.organization_id == organization_id,
                    OrganizationInvitation.invitee_identity_id == invitee_id,
                )
            )
        ).scalar_one_or_none()
        if existing is not None:
            if existing.status != INVITATION_REVOKED:
                raise AlreadyInvited
            # A revoked invitation is reusable: reactivate the one row rather
            # than fighting the per-organization unique constraint.
            existing.status = INVITATION_PENDING
            existing.invited_by = actor
            existing.created_at = datetime.now(tz=UTC)
            existing.responded_at = None
            invitation = existing
        else:
            invitation = OrganizationInvitation(
                organization_id=organization_id,
                invitee_identity_id=invitee_id,
                invited_by=actor,
            )
            session.add(invitation)
        await session.commit()
        await session.refresh(invitation)
        return invitation


async def accept_invitation(
    factory: async_sessionmaker[AsyncSession], actor: uuid.UUID, invitation_id: uuid.UUID
) -> OrganizationMember:
    """The invited identity accepts with its own token and becomes a manager."""
    async with factory() as session:
        invitation = (
            await session.execute(
                select(OrganizationInvitation)
                .where(OrganizationInvitation.id == invitation_id)
                .with_for_update()
            )
        ).scalar_one_or_none()
        if invitation is None:
            raise UnknownInvitation
        if invitation.invitee_identity_id != actor:
            raise NotInvitee
        if invitation.status != INVITATION_PENDING:
            raise InvitationNotPending
        if await session.get(
            OrganizationMember, (invitation.organization_id, actor)
        ):
            raise AlreadyInvited
        member = OrganizationMember(
            organization_id=invitation.organization_id,
            identity_id=actor,
            role=MANAGER,
        )
        session.add(member)
        invitation.status = INVITATION_ACCEPTED
        invitation.responded_at = datetime.now(tz=UTC)
        await session.commit()
        await session.refresh(member)
        return member


async def revoke_invitation(
    factory: async_sessionmaker[AsyncSession], actor: uuid.UUID, invitation_id: uuid.UUID
) -> OrganizationInvitation:
    """An owner cancels a still-pending invitation."""
    async with factory() as session:
        invitation = (
            await session.execute(
                select(OrganizationInvitation)
                .where(OrganizationInvitation.id == invitation_id)
                .with_for_update()
            )
        ).scalar_one_or_none()
        if invitation is None:
            raise UnknownInvitation
        organization = await session.get(Organization, invitation.organization_id)
        if organization is None:
            raise UnknownOrganization
        if organization.owner_identity_id != actor:
            raise NotOrganizationOwner
        if invitation.status != INVITATION_PENDING:
            raise InvitationNotPending
        invitation.status = INVITATION_REVOKED
        invitation.responded_at = datetime.now(tz=UTC)
        await session.commit()
        await session.refresh(invitation)
        return invitation


async def list_invitations(
    factory: async_sessionmaker[AsyncSession], actor: uuid.UUID, organization_id: uuid.UUID
) -> list[OrganizationInvitation]:
    """List invitations for an organization the actor belongs to."""
    async with factory() as session:
        organization = await session.get(Organization, organization_id)
        if organization is None:
            raise UnknownOrganization
        await _require_org_actor(session, organization, actor)
        rows = (
            await session.execute(
                select(OrganizationInvitation)
                .where(OrganizationInvitation.organization_id == organization_id)
                .order_by(OrganizationInvitation.created_at)
            )
        ).scalars().all()
        return list(rows)


async def list_members(
    factory: async_sessionmaker[AsyncSession], actor: uuid.UUID, organization_id: uuid.UUID
) -> list[OrganizationMember]:
    """List registry-scoped roles for an organization the actor belongs to."""
    async with factory() as session:
        organization = await session.get(Organization, organization_id)
        if organization is None:
            raise UnknownOrganization
        await _require_org_actor(session, organization, actor)
        rows = (
            await session.execute(
                select(OrganizationMember)
                .where(OrganizationMember.organization_id == organization_id)
                .order_by(OrganizationMember.joined_at)
            )
        ).scalars().all()
        return list(rows)
