"""Trusted Contacts API endpoints (F-20)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.notifications import NotificationAdapter, SimulatedNotificationAdapter
from app.core.database import get_db
from app.core.dependencies import ActorContext, require_consent, require_registered_user
from app.modules.trusted_contacts.schemas import (
    TrustedContactConfirmRequest,
    TrustedContactCreateRequest,
    TrustedContactResponse,
)
from app.modules.trusted_contacts.service import (
    confirm_trusted_contact,
    create_trusted_contact,
    list_trusted_contacts,
    revoke_trusted_contact,
)

trusted_contacts_router = APIRouter(prefix="/trusted-contacts", tags=["trusted-contacts"])


def get_notification_adapter() -> NotificationAdapter:
    return SimulatedNotificationAdapter()


@trusted_contacts_router.get("", response_model=list[TrustedContactResponse])
async def get_my_trusted_contacts(
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[TrustedContactResponse]:
    """List trusted/emergency contacts designated by the user."""
    return await list_trusted_contacts(db, owner_user_id=actor.subject_id)


@trusted_contacts_router.post(
    "",
    response_model=TrustedContactResponse,
    status_code=status.HTTP_201_CREATED,
)
async def invite_trusted_contact(
    payload: TrustedContactCreateRequest,
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    _: Annotated[ActorContext, Depends(require_consent("trusted_contact_sharing"))],
    db: Annotated[AsyncSession, Depends(get_db)],
    notifier: Annotated[NotificationAdapter, Depends(get_notification_adapter)],
) -> TrustedContactResponse:
    """Designate a trusted contact (requires trusted_contact_sharing consent, FR-201)."""
    return await create_trusted_contact(
        db,
        owner_user_id=actor.subject_id,
        payload=payload,
        notifier=notifier,
    )


@trusted_contacts_router.post("/{contact_id}/confirm", response_model=TrustedContactResponse)
async def confirm_contact_invitation(
    contact_id: uuid.UUID,
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    payload: TrustedContactConfirmRequest | None = None,
) -> TrustedContactResponse:
    """Confirm a trusted contact (in-app accept or simulated SMS verification code)."""
    code = payload.confirmation_code if payload else None
    return await confirm_trusted_contact(
        db,
        contact_id=contact_id,
        actor_user_id=actor.subject_id,
        confirmation_code=code,
    )


@trusted_contacts_router.post("/{contact_id}/revoke", response_model=TrustedContactResponse)
async def revoke_contact_access(
    contact_id: uuid.UUID,
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> TrustedContactResponse:
    """Immediately revoke a trusted contact's access (FR-202)."""
    return await revoke_trusted_contact(
        db,
        contact_id=contact_id,
        owner_user_id=actor.subject_id,
    )
