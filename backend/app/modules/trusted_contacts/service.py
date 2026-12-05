"""Trusted contact service with simulated SMS verification and revocation (F-20)."""

import secrets
import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.notifications import NotificationAdapter
from app.core.audit import record_audit_event
from app.core.config import get_settings
from app.core.exceptions import AppError, ForbiddenError, NotFoundError
from app.core.security import FieldEncryptor, hash_token
from app.modules.auth.models import PublicProfile
from app.modules.trusted_contacts.models import TrustedContact
from app.modules.trusted_contacts.schemas import (
    TrustedContactCreateRequest,
    TrustedContactResponse,
)


def _to_response(
    row: TrustedContact,
    *,
    simulated_code: str | None = None,
) -> TrustedContactResponse:
    return TrustedContactResponse(
        id=row.id,
        display_name=row.display_name,
        relationship_label=row.relationship_label,
        contact_channel=row.contact_channel,
        status=row.status,
        confirmed_at=row.confirmed_at,
        revoked_at=row.revoked_at,
        created_at=row.created_at,
        simulated_confirmation_code=simulated_code,
    )


async def count_confirmed_trusted_contacts(db: AsyncSession, user_id: uuid.UUID) -> int:
    """Count active confirmed emergency/trusted contacts for Walking Buddy eligibility."""
    stmt = select(func.count(TrustedContact.id)).where(
        TrustedContact.owner_user_id == user_id,
        TrustedContact.status == "confirmed",
    )
    return int((await db.execute(stmt)).scalar_one() or 0)


async def list_trusted_contacts(
    db: AsyncSession,
    *,
    owner_user_id: uuid.UUID,
) -> list[TrustedContactResponse]:
    rows = (
        await db.execute(
            select(TrustedContact)
            .where(TrustedContact.owner_user_id == owner_user_id)
            .order_by(TrustedContact.created_at)
        )
    ).scalars().all()
    return [_to_response(r) for r in rows]


async def create_trusted_contact(
    db: AsyncSession,
    *,
    owner_user_id: uuid.UUID,
    payload: TrustedContactCreateRequest,
    notifier: NotificationAdapter,
) -> TrustedContactResponse:
    encryptor = FieldEncryptor()
    target_user_id: uuid.UUID | None = None
    encrypted_value: str | None = None
    code_hash: str | None = None
    simulated_code: str | None = None

    if payload.contact_channel == "in_app":
        assert payload.target_profile_id is not None
        pub = (
            await db.execute(
                select(PublicProfile).where(PublicProfile.id == payload.target_profile_id)
            )
        ).scalar_one_or_none()
        if pub is None:
            raise NotFoundError("Target user profile not found.")
        if pub.user_id == owner_user_id:
            raise AppError("You cannot add yourself as a trusted contact.", code="invalid_contact")
        target_user_id = pub.user_id
    else:
        assert payload.phone is not None
        encrypted_value = encryptor.encrypt_text(payload.phone)
        raw_code = f"{secrets.randbelow(900000) + 100000}"
        code_hash = hash_token(raw_code)
        res = await notifier.send(
            recipient=payload.phone,
            channel="sms",
            message=f"Verification code: {raw_code}",
            discreet=True,
        )
        if res.is_simulated and get_settings().APP_ENV != "production":
            simulated_code = raw_code

    row = TrustedContact(
        owner_user_id=owner_user_id,
        display_name=payload.display_name.strip(),
        relationship_label=payload.relationship_label.strip()
        if payload.relationship_label
        else None,
        contact_channel=payload.contact_channel,
        contact_value_encrypted=encrypted_value,
        target_user_id=target_user_id,
        confirmation_code_hash=code_hash,
        status="invited",
    )
    db.add(row)
    await db.flush()

    await record_audit_event(
        db,
        actor_type="user",
        actor_id=owner_user_id,
        actor_role="user",
        action="trusted_contacts.invited",
        resource_type="trusted_contact",
        resource_id=row.id,
        metadata_safe={"channel": payload.contact_channel},
    )
    await db.commit()
    await db.refresh(row)
    return _to_response(row, simulated_code=simulated_code)


async def confirm_trusted_contact(
    db: AsyncSession,
    *,
    contact_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    confirmation_code: str | None = None,
) -> TrustedContactResponse:
    row = (
        await db.execute(select(TrustedContact).where(TrustedContact.id == contact_id))
    ).scalar_one_or_none()
    if row is None:
        raise NotFoundError("Trusted contact invitation not found.")
    if row.status == "revoked":
        raise AppError("This trusted contact has been revoked.", code="contact_revoked")

    if row.contact_channel == "in_app":
        if row.target_user_id != actor_user_id:
            raise ForbiddenError("Only the invited user may confirm an in-app trusted contact.")
    else:
        if row.owner_user_id != actor_user_id:
            raise ForbiddenError("Only the account owner may verify an SMS trusted contact code.")
        if not confirmation_code or not row.confirmation_code_hash:
            raise AppError("Confirmation code is required.", code="code_required")
        if hash_token(confirmation_code.strip()) != row.confirmation_code_hash:
            raise AppError("Invalid confirmation code.", code="invalid_confirmation_code")

    row.status = "confirmed"
    row.confirmed_at = datetime.now(UTC)
    await db.commit()
    await db.refresh(row)
    return _to_response(row)


async def revoke_trusted_contact(
    db: AsyncSession,
    *,
    contact_id: uuid.UUID,
    owner_user_id: uuid.UUID,
) -> TrustedContactResponse:
    row = (
        await db.execute(
            select(TrustedContact).where(
                TrustedContact.id == contact_id,
                TrustedContact.owner_user_id == owner_user_id,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise NotFoundError("Trusted contact not found.")

    row.status = "revoked"
    row.revoked_at = datetime.now(UTC)
    await record_audit_event(
        db,
        actor_type="user",
        actor_id=owner_user_id,
        actor_role="user",
        action="trusted_contacts.revoked",
        resource_type="trusted_contact",
        resource_id=row.id,
    )
    await db.commit()
    await db.refresh(row)
    return _to_response(row)
