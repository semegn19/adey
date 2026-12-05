"""Digital Incident Diary service with field & audio encryption (FR-180 to FR-184)."""

import hashlib
import json
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.storage import StorageAdapter
from app.core.exceptions import NotFoundError
from app.core.security import FieldEncryptor
from app.core.uploads import validate_audio_upload
from app.modules.diary.models import IncidentDiaryEntry
from app.modules.diary.schemas import (
    DiaryEntryCreateRequest,
    DiaryEntryResponse,
    DiaryEntryUpdateRequest,
    DiaryExportItem,
    DiaryExportResponse,
)

DIARY_LEGAL_DISCLAIMER = (
    "Personal record maintained by the user. BRUH-Enat does not represent or guarantee that "
    "diary entries or timestamps are automatically admissible as legal evidence (FR-184)."
)


def _compute_digest(
    *,
    title: str,
    narrative: str,
    incident_occurred_at: datetime | None,
    location_text: str | None,
) -> str:
    payload = json.dumps(
        {
            "title": title,
            "narrative": narrative,
            "incident_occurred_at": incident_occurred_at.isoformat()
            if incident_occurred_at
            else None,
            "location_text": location_text,
        },
        sort_keys=True,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _decrypt_entry(row: IncidentDiaryEntry, encryptor: FieldEncryptor) -> DiaryEntryResponse:
    return DiaryEntryResponse(
        id=row.id,
        title=encryptor.decrypt_text(row.title_encrypted),
        narrative=encryptor.decrypt_text(row.narrative_encrypted),
        incident_occurred_at=row.incident_occurred_at,
        location_text=(
            encryptor.decrypt_text(row.location_text_encrypted)
            if row.location_text_encrypted
            else None
        ),
        category=row.category,
        person=(
            encryptor.decrypt_text(row.person_encrypted)
            if row.person_encrypted
            else None
        ),
        relationship=(
            encryptor.decrypt_text(row.relationship_encrypted)
            if row.relationship_encrypted
            else None
        ),
        witnesses=(
            encryptor.decrypt_text(row.witnesses_encrypted)
            if row.witnesses_encrypted
            else None
        ),
        impact=(
            encryptor.decrypt_text(row.impact_encrypted)
            if row.impact_encrypted
            else None
        ),
        next_steps=(
            encryptor.decrypt_text(row.next_steps_encrypted)
            if row.next_steps_encrypted
            else None
        ),
        tags=list(row.tags),
        content_sha256=row.content_sha256,
        has_audio=row.audio_storage_ref is not None,
        audio_filename=row.audio_filename,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


async def _get_owned_entry(
    db: AsyncSession,
    *,
    entry_id: uuid.UUID,
    user_id: uuid.UUID,
) -> IncidentDiaryEntry:
    # Return 404 even if owned by another user so existence is never leaked (FR-182)
    row = (
        await db.execute(
            select(IncidentDiaryEntry).where(
                IncidentDiaryEntry.id == entry_id,
                IncidentDiaryEntry.user_id == user_id,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise NotFoundError("Diary entry not found.")
    return row


async def list_diary_entries(db: AsyncSession, *, user_id: uuid.UUID) -> list[DiaryEntryResponse]:
    rows = (
        await db.execute(
            select(IncidentDiaryEntry)
            .where(IncidentDiaryEntry.user_id == user_id)
            .order_by(desc(IncidentDiaryEntry.created_at))
        )
    ).scalars().all()
    encryptor = FieldEncryptor()
    return [_decrypt_entry(r, encryptor) for r in rows]


async def create_diary_entry(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    payload: DiaryEntryCreateRequest,
) -> DiaryEntryResponse:
    encryptor = FieldEncryptor()
    title = payload.title.strip()
    narrative = payload.narrative.strip()
    loc = payload.location_text.strip() if payload.location_text else None
    category = payload.category.strip() if payload.category else None
    person = payload.person.strip() if payload.person else None
    relationship = payload.relationship.strip() if payload.relationship else None
    witnesses = payload.witnesses.strip() if payload.witnesses else None
    impact = payload.impact.strip() if payload.impact else None
    next_steps = payload.next_steps.strip() if payload.next_steps else None
    digest = _compute_digest(
        title=title,
        narrative=narrative,
        incident_occurred_at=payload.incident_occurred_at,
        location_text=loc,
    )
    now = datetime.now(UTC)
    history = [{"event": "created", "at": now.isoformat(), "content_sha256": digest}]

    row = IncidentDiaryEntry(
        user_id=user_id,
        title_encrypted=encryptor.encrypt_text(title),
        narrative_encrypted=encryptor.encrypt_text(narrative),
        incident_occurred_at=payload.incident_occurred_at,
        location_text_encrypted=encryptor.encrypt_text(loc) if loc else None,
        category=category,
        person_encrypted=encryptor.encrypt_text(person) if person else None,
        relationship_encrypted=encryptor.encrypt_text(relationship) if relationship else None,
        witnesses_encrypted=encryptor.encrypt_text(witnesses) if witnesses else None,
        impact_encrypted=encryptor.encrypt_text(impact) if impact else None,
        next_steps_encrypted=encryptor.encrypt_text(next_steps) if next_steps else None,
        tags=payload.tags,
        content_sha256=digest,
        edit_history_encrypted=encryptor.encrypt_text(json.dumps(history)),
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return _decrypt_entry(row, encryptor)


async def get_diary_entry(
    db: AsyncSession,
    *,
    entry_id: uuid.UUID,
    user_id: uuid.UUID,
) -> DiaryEntryResponse:
    row = await _get_owned_entry(db, entry_id=entry_id, user_id=user_id)
    return _decrypt_entry(row, FieldEncryptor())


async def update_diary_entry(
    db: AsyncSession,
    *,
    entry_id: uuid.UUID,
    user_id: uuid.UUID,
    payload: DiaryEntryUpdateRequest,
) -> DiaryEntryResponse:
    row = await _get_owned_entry(db, entry_id=entry_id, user_id=user_id)
    encryptor = FieldEncryptor()

    title = payload.title.strip() if payload.title is not None else encryptor.decrypt_text(
        row.title_encrypted
    )
    narrative = (
        payload.narrative.strip()
        if payload.narrative is not None
        else encryptor.decrypt_text(row.narrative_encrypted)
    )
    occurred = (
        payload.incident_occurred_at
        if payload.incident_occurred_at is not None
        else row.incident_occurred_at
    )
    loc = (
        payload.location_text.strip()
        if payload.location_text is not None
        else (
            encryptor.decrypt_text(row.location_text_encrypted)
            if row.location_text_encrypted
            else None
        )
    )

    digest = _compute_digest(
        title=title,
        narrative=narrative,
        incident_occurred_at=occurred,
        location_text=loc,
    )
    history: list[dict[str, Any]] = json.loads(encryptor.decrypt_text(row.edit_history_encrypted))
    history.append(
        {"event": "updated", "at": datetime.now(UTC).isoformat(), "content_sha256": digest}
    )

    row.title_encrypted = encryptor.encrypt_text(title)
    row.narrative_encrypted = encryptor.encrypt_text(narrative)
    row.incident_occurred_at = occurred
    row.location_text_encrypted = encryptor.encrypt_text(loc) if loc else None
    if payload.category is not None:
        row.category = payload.category.strip() or None
    if payload.person is not None:
        val = payload.person.strip()
        row.person_encrypted = encryptor.encrypt_text(val) if val else None
    if payload.relationship is not None:
        val = payload.relationship.strip()
        row.relationship_encrypted = encryptor.encrypt_text(val) if val else None
    if payload.witnesses is not None:
        val = payload.witnesses.strip()
        row.witnesses_encrypted = encryptor.encrypt_text(val) if val else None
    if payload.impact is not None:
        val = payload.impact.strip()
        row.impact_encrypted = encryptor.encrypt_text(val) if val else None
    if payload.next_steps is not None:
        val = payload.next_steps.strip()
        row.next_steps_encrypted = encryptor.encrypt_text(val) if val else None
    if payload.tags is not None:
        row.tags = payload.tags
    row.content_sha256 = digest
    row.edit_history_encrypted = encryptor.encrypt_text(json.dumps(history))

    await db.commit()
    await db.refresh(row)
    return _decrypt_entry(row, encryptor)


async def attach_diary_audio(
    db: AsyncSession,
    *,
    storage: StorageAdapter,
    entry_id: uuid.UUID,
    user_id: uuid.UUID,
    filename: str,
    content: bytes,
) -> DiaryEntryResponse:
    row = await _get_owned_entry(db, entry_id=entry_id, user_id=user_id)
    safe_name, ext = validate_audio_upload(filename, content)

    if row.audio_storage_ref:
        await storage.delete(row.audio_storage_ref)

    ref = await storage.save_encrypted(content, namespace="diary_audio", extension=ext)
    row.audio_storage_ref = ref
    row.audio_filename = safe_name
    await db.commit()
    await db.refresh(row)
    return _decrypt_entry(row, FieldEncryptor())


async def download_diary_audio(
    db: AsyncSession,
    *,
    storage: StorageAdapter,
    entry_id: uuid.UUID,
    user_id: uuid.UUID,
) -> tuple[bytes, str]:
    row = await _get_owned_entry(db, entry_id=entry_id, user_id=user_id)
    if not row.audio_storage_ref:
        raise NotFoundError("No audio attachment found on this diary entry.")
    data = await storage.read_decrypted(row.audio_storage_ref)
    return data, row.audio_filename or "recording.ogg"


async def delete_diary_entry(
    db: AsyncSession,
    *,
    storage: StorageAdapter,
    entry_id: uuid.UUID,
    user_id: uuid.UUID,
) -> None:
    row = await _get_owned_entry(db, entry_id=entry_id, user_id=user_id)
    if row.audio_storage_ref:
        await storage.delete(row.audio_storage_ref)
    await db.delete(row)
    await db.commit()


async def export_diary(db: AsyncSession, *, user_id: uuid.UUID) -> DiaryExportResponse:
    rows = (
        await db.execute(
            select(IncidentDiaryEntry)
            .where(IncidentDiaryEntry.user_id == user_id)
            .order_by(IncidentDiaryEntry.created_at)
        )
    ).scalars().all()
    encryptor = FieldEncryptor()
    items: list[DiaryExportItem] = []
    for row in rows:
        base = _decrypt_entry(row, encryptor)
        history = json.loads(encryptor.decrypt_text(row.edit_history_encrypted))
        items.append(DiaryExportItem(**base.model_dump(), edit_history=history))
    return DiaryExportResponse(
        disclaimer=DIARY_LEGAL_DISCLAIMER,
        exported_at=datetime.now(UTC),
        entry_count=len(items),
        entries=items,
    )
