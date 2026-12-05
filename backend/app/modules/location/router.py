"""Live Location Sharing API endpoints (F-12)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import ActorContext, require_consent, require_registered_user
from app.modules.location.schemas import (
    LocationPingRequest,
    LocationShareCreateRequest,
    LocationShareResponse,
)
from app.modules.location.service import (
    get_location_share,
    list_active_location_shares,
    list_incoming_location_shares,
    ping_location_share,
    start_location_share,
    stop_all_user_location_shares,
    stop_location_share,
)

location_router = APIRouter(prefix="/location-shares", tags=["location-sharing"])


@location_router.get("/active", response_model=list[LocationShareResponse])
async def get_my_active_location_shares(
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[LocationShareResponse]:
    """List currently active location-sharing sessions for the owner (FR-122)."""
    return await list_active_location_shares(db, owner_user_id=actor.subject_id)


@location_router.get("/incoming", response_model=list[LocationShareResponse])
async def get_incoming_location_shares(
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[LocationShareResponse]:
    """List active location-sharing sessions shared with the caller."""
    return await list_incoming_location_shares(db, viewer_user_id=actor.subject_id)


@location_router.post("/stop-all")
async def stop_all_location_shares_endpoint(
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict[str, int]:
    """Immediately stop all active live location shares owned by the caller."""
    stopped = await stop_all_user_location_shares(db, owner_user_id=actor.subject_id)
    return {"stopped": stopped}


@location_router.post(
    "",
    response_model=LocationShareResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_location_share(
    payload: LocationShareCreateRequest,
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    _: Annotated[ActorContext, Depends(require_consent("live_location_sharing"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> LocationShareResponse:
    """Start a consent-gated, time-bounded live location session (FR-120, FR-121)."""
    return await start_location_share(db, owner_user_id=actor.subject_id, payload=payload)


@location_router.post("/{session_id}/ping", response_model=LocationShareResponse)
async def update_location_ping(
    session_id: uuid.UUID,
    payload: LocationPingRequest,
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> LocationShareResponse:
    """Publish a coordinate update to authorized recipients."""
    return await ping_location_share(
        db,
        session_id=session_id,
        owner_user_id=actor.subject_id,
        lat=payload.lat,
        lng=payload.lng,
    )


@location_router.post("/{session_id}/stop", response_model=LocationShareResponse)
async def stop_active_location_share(
    session_id: uuid.UUID,
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> LocationShareResponse:
    """Immediately terminate an active live location-sharing session (FR-123)."""
    return await stop_location_share(db, session_id=session_id, owner_user_id=actor.subject_id)


@location_router.get("/{session_id}", response_model=LocationShareResponse)
async def view_location_share(
    session_id: uuid.UUID,
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> LocationShareResponse:
    """View live location strictly if caller is owner or authorized recipient (FR-124)."""
    return await get_location_share(db, session_id=session_id, viewer_user_id=actor.subject_id)
