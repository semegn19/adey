"""Digital Incident Diary API endpoints (F-18)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, Response, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.storage import StorageAdapter, get_storage_adapter
from app.core.database import get_db
from app.core.dependencies import (
    ActorContext,
    require_consent,
    require_reauthenticated_user,
    require_registered_user,
)
from app.core.uploads import MAX_AUDIO_UPLOAD_BYTES, read_bounded_upload
from app.modules.diary.schemas import (
    DiaryEntryCreateRequest,
    DiaryEntryResponse,
    DiaryEntryUpdateRequest,
    DiaryExportResponse,
)
from app.modules.diary.service import (
    attach_diary_audio,
    create_diary_entry,
    delete_diary_entry,
    download_diary_audio,
    export_diary,
    get_diary_entry,
    list_diary_entries,
    update_diary_entry,
)

diary_router = APIRouter(prefix="/diary", tags=["incident-diary"])


@diary_router.get("/entries", response_model=list[DiaryEntryResponse])
async def list_my_diary_entries(
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[DiaryEntryResponse]:
    """List decrypted private incident diary entries owned by the caller."""
    return await list_diary_entries(db, user_id=actor.subject_id)


@diary_router.post(
    "/entries",
    response_model=DiaryEntryResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_my_diary_entry(
    payload: DiaryEntryCreateRequest,
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DiaryEntryResponse:
    """Create a private encrypted incident diary entry (FR-180, FR-182)."""
    return await create_diary_entry(db, user_id=actor.subject_id, payload=payload)


@diary_router.get("/entries/{entry_id}", response_model=DiaryEntryResponse)
async def read_my_diary_entry(
    entry_id: uuid.UUID,
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DiaryEntryResponse:
    """Read a single private diary entry."""
    return await get_diary_entry(db, entry_id=entry_id, user_id=actor.subject_id)


@diary_router.patch("/entries/{entry_id}", response_model=DiaryEntryResponse)
async def edit_my_diary_entry(
    entry_id: uuid.UUID,
    payload: DiaryEntryUpdateRequest,
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DiaryEntryResponse:
    """Update a diary entry and append an integrity digest snapshot."""
    return await update_diary_entry(
        db,
        entry_id=entry_id,
        user_id=actor.subject_id,
        payload=payload,
    )


@diary_router.post("/entries/{entry_id}/audio", response_model=DiaryEntryResponse)
async def upload_diary_audio(
    entry_id: uuid.UUID,
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    _: Annotated[ActorContext, Depends(require_consent("incident_diary_audio"))],
    db: Annotated[AsyncSession, Depends(get_db)],
    storage: Annotated[StorageAdapter, Depends(get_storage_adapter)],
    file: Annotated[UploadFile, File(...)],
) -> DiaryEntryResponse:
    """Attach an encrypted voice recording (requires incident_diary_audio consent, FR-181)."""
    content = await read_bounded_upload(file, max_bytes=MAX_AUDIO_UPLOAD_BYTES)
    return await attach_diary_audio(
        db,
        storage=storage,
        entry_id=entry_id,
        user_id=actor.subject_id,
        filename=file.filename or "recording.ogg",
        content=content,
    )


@diary_router.get("/entries/{entry_id}/audio")
async def get_diary_audio(
    entry_id: uuid.UUID,
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    storage: Annotated[StorageAdapter, Depends(get_storage_adapter)],
) -> Response:
    """Stream decrypted audio clip strictly to the diary entry owner."""
    data, filename = await download_diary_audio(
        db,
        storage=storage,
        entry_id=entry_id,
        user_id=actor.subject_id,
    )
    return Response(
        content=data,
        media_type="application/octet-stream",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@diary_router.delete("/entries/{entry_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_diary_entry(
    entry_id: uuid.UUID,
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    storage: Annotated[StorageAdapter, Depends(get_storage_adapter)],
) -> None:
    """Permanently delete a diary entry and any encrypted audio attachment."""
    await delete_diary_entry(db, storage=storage, entry_id=entry_id, user_id=actor.subject_id)


@diary_router.get("/export", response_model=DiaryExportResponse)
async def export_my_diary(
    actor: Annotated[ActorContext, Depends(require_reauthenticated_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DiaryExportResponse:
    """Export private diary records in JSON with FR-184 legal-admissibility disclaimer."""
    return await export_diary(db, user_id=actor.subject_id)
