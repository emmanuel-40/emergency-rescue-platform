"""Invitation and membership endpoints, scoped to verified token subjects."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.api.deps import get_current_actor
from app.schemas.membership import InvitationCreate, InvitationRead, MemberRead
from app.services.onboarding import (
    AlreadyInvited,
    InvitationNotPending,
    NotInvitee,
    NotOrganizationMember,
    NotOrganizationOwner,
    OnboardingError,
    UnknownInvitation,
    UnknownOrganization,
    UnknownResident,
    accept_invitation,
    invite_manager,
    list_invitations,
    list_members,
    revoke_invitation,
)

router = APIRouter(tags=["membership"])


def _http_error(exc: OnboardingError) -> HTTPException:
    """Translate domain failures into stable DEMO HTTP responses."""
    if isinstance(exc, UnknownOrganization):
        return HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="unknown organization"
        )
    if isinstance(exc, UnknownResident):
        return HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="unknown resident"
        )
    if isinstance(exc, UnknownInvitation):
        return HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="unknown invitation"
        )
    if isinstance(exc, NotOrganizationOwner):
        return HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="not the organization owner"
        )
    if isinstance(exc, NotOrganizationMember):
        return HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="not an owner or manager of this organization",
        )
    if isinstance(exc, NotInvitee):
        return HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="not the invited identity"
        )
    if isinstance(exc, AlreadyInvited):
        return HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="already invited or a member"
        )
    if isinstance(exc, InvitationNotPending):
        return HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="invitation is not pending"
        )
    raise exc


@router.post(
    "/v1/organizations/{organization_id}/invitations",
    response_model=InvitationRead,
    status_code=status.HTTP_201_CREATED,
)
async def invite(
    organization_id: uuid.UUID,
    payload: InvitationCreate,
    request: Request,
    actor: Annotated[uuid.UUID, Depends(get_current_actor)],
) -> InvitationRead:
    """Let an owner invite a projected resident to become a manager."""
    try:
        invitation = await invite_manager(
            request.app.state.sessionmaker, actor, organization_id, payload.identity_id
        )
    except OnboardingError as exc:
        raise _http_error(exc) from exc
    return InvitationRead.model_validate(invitation)


@router.get(
    "/v1/organizations/{organization_id}/invitations",
    response_model=list[InvitationRead],
)
async def invitations(
    organization_id: uuid.UUID,
    request: Request,
    actor: Annotated[uuid.UUID, Depends(get_current_actor)],
) -> list[InvitationRead]:
    """List an organization's invitations for its owner or managers."""
    try:
        rows = await list_invitations(
            request.app.state.sessionmaker, actor, organization_id
        )
    except OnboardingError as exc:
        raise _http_error(exc) from exc
    return [InvitationRead.model_validate(row) for row in rows]


@router.get(
    "/v1/organizations/{organization_id}/members",
    response_model=list[MemberRead],
)
async def members(
    organization_id: uuid.UUID,
    request: Request,
    actor: Annotated[uuid.UUID, Depends(get_current_actor)],
) -> list[MemberRead]:
    """List organization-scoped roles for its owner or managers."""
    try:
        rows = await list_members(
            request.app.state.sessionmaker, actor, organization_id
        )
    except OnboardingError as exc:
        raise _http_error(exc) from exc
    return [MemberRead.model_validate(row) for row in rows]


@router.post("/v1/invitations/{invitation_id}/accept", response_model=MemberRead)
async def accept(
    invitation_id: uuid.UUID,
    request: Request,
    actor: Annotated[uuid.UUID, Depends(get_current_actor)],
) -> MemberRead:
    """The invited identity accepts with its own token."""
    try:
        member = await accept_invitation(
            request.app.state.sessionmaker, actor, invitation_id
        )
    except OnboardingError as exc:
        raise _http_error(exc) from exc
    return MemberRead.model_validate(member)


@router.post("/v1/invitations/{invitation_id}/revoke", response_model=InvitationRead)
async def revoke(
    invitation_id: uuid.UUID,
    request: Request,
    actor: Annotated[uuid.UUID, Depends(get_current_actor)],
) -> InvitationRead:
    """An owner cancels a still-pending invitation."""
    try:
        invitation = await revoke_invitation(
            request.app.state.sessionmaker, actor, invitation_id
        )
    except OnboardingError as exc:
        raise _http_error(exc) from exc
    return InvitationRead.model_validate(invitation)
