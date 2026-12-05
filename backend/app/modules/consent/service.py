"""Consent management service (FR-150 to FR-156)."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import desc, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.exceptions import AppError, NotFoundError
from app.modules.consent.catalogue import CONSENT_CATALOGUE, ConsentPurposeSpec
from app.modules.consent.models import ConsentRecord
from app.modules.consent.schemas import ConsentStatusResponse


def _get_spec(purpose: str) -> ConsentPurposeSpec:
    spec = CONSENT_CATALOGUE.get(purpose)
    if spec is None:
        raise NotFoundError(f"Unknown consent purpose: {purpose}")
    return spec


async def get_latest_consent_map(
    db: AsyncSession,
    *,
    subject_type: str,
    subject_id: uuid.UUID,
) -> dict[str, ConsentRecord]:
    """Fetch the latest consent decision for each purpose for a subject."""
    stmt = (
        select(ConsentRecord)
        .where(
            ConsentRecord.subject_type == subject_type,
            ConsentRecord.subject_id == subject_id,
        )
        .order_by(desc(ConsentRecord.granted_at), desc(ConsentRecord.id))
    )
    rows = (await db.execute(stmt)).scalars().all()
    latest: dict[str, ConsentRecord] = {}
    for row in rows:
        if row.purpose not in latest:
            latest[row.purpose] = row
    return latest


async def has_active_consent(
    db: AsyncSession,
    *,
    subject_type: str,
    subject_id: uuid.UUID,
    purpose: str,
) -> bool:
    """Return True only if the subject currently has an active granted consent for purpose."""
    _get_spec(purpose)
    stmt = (
        select(ConsentRecord)
        .where(
            ConsentRecord.subject_type == subject_type,
            ConsentRecord.subject_id == subject_id,
            ConsentRecord.purpose == purpose,
        )
        .order_by(desc(ConsentRecord.granted_at), desc(ConsentRecord.id))
        .limit(1)
    )
    record = (await db.execute(stmt)).scalar_one_or_none()
    return bool(record and record.granted and record.withdrawn_at is None)


async def list_consent_statuses(
    db: AsyncSession,
    *,
    subject_type: str,
    subject_id: uuid.UUID,
    lang: str = "en",
) -> list[ConsentStatusResponse]:
    """Return status across every unbundled purpose in the catalogue."""
    latest = await get_latest_consent_map(
        db,
        subject_type=subject_type,
        subject_id=subject_id,
    )
    results: list[ConsentStatusResponse] = []
    for purpose, spec in CONSENT_CATALOGUE.items():
        rec = latest.get(purpose)
        is_granted = bool(rec and rec.granted and rec.withdrawn_at is None)
        results.append(
            ConsentStatusResponse(
                purpose=spec.purpose,
                title=spec.localized_title(lang),
                description=spec.localized_description(lang),
                policy_version=rec.policy_version if rec else spec.policy_version,
                granted=is_granted,
                granted_at=rec.granted_at if rec else None,
                withdrawn_at=rec.withdrawn_at if rec else None,
            )
        )
    return results


async def grant_consent(
    db: AsyncSession,
    *,
    subject_type: str,
    subject_id: uuid.UUID,
    actor_role: str,
    purpose: str,
    policy_version: str,
) -> ConsentRecord:
    """Record explicit consent for a single unbundled purpose."""
    spec = _get_spec(purpose)
    if policy_version != spec.policy_version:
        raise AppError(
            f"Policy version mismatch for '{purpose}'. Expected '{spec.policy_version}'.",
            code="policy_version_mismatch",
        )

    record = ConsentRecord(
        subject_type=subject_type,
        subject_id=subject_id,
        purpose=purpose,
        policy_version=policy_version,
        granted=True,
        granted_at=datetime.now(UTC),
        withdrawn_at=None,
    )
    db.add(record)
    await record_audit_event(
        db,
        actor_type=subject_type,
        actor_id=subject_id,
        actor_role=actor_role,
        action="consent.granted",
        resource_type="consent_record",
        metadata_safe={"purpose": purpose, "policy_version": policy_version},
    )
    await db.commit()
    await db.refresh(record)
    return record


async def withdraw_consent(
    db: AsyncSession,
    *,
    subject_type: str,
    subject_id: uuid.UUID,
    actor_role: str,
    purpose: str,
    lang: str = "en",
) -> tuple[ConsentRecord, str]:
    """Withdraw consent for an optional purpose and explain retention rules (FR-154, FR-155)."""
    spec = _get_spec(purpose)
    now = datetime.now(UTC)
    record = ConsentRecord(
        subject_type=subject_type,
        subject_id=subject_id,
        purpose=purpose,
        policy_version=spec.policy_version,
        granted=False,
        granted_at=now,
        withdrawn_at=now,
    )
    db.add(record)
    if subject_type == "user" and purpose == "nearby_sos_responder":
        from sqlalchemy import delete as sa_delete

        from app.modules.safety.models import NearbyResponderPresence

        await db.execute(
            sa_delete(NearbyResponderPresence).where(
                NearbyResponderPresence.user_id == subject_id
            )
        )
    elif subject_type == "user" and purpose == "nearby_sos_broadcast":
        from app.modules.safety.models import SafetyEvent

        await db.execute(
            update(SafetyEvent)
            .where(SafetyEvent.user_id == subject_id)
            .values(anchor_lat_encrypted=None, anchor_lng_encrypted=None)
        )
    await record_audit_event(
        db,
        actor_type=subject_type,
        actor_id=subject_id,
        actor_role=actor_role,
        action="consent.withdrawn",
        resource_type="consent_record",
        metadata_safe={"purpose": purpose, "policy_version": spec.policy_version},
    )
    await db.commit()
    await db.refresh(record)
    return record, spec.localized_retention(lang)
