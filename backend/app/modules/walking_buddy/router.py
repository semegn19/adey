"""Walking Buddy API endpoints (F-01)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.notifications import NotificationAdapter
from app.core.database import get_db
from app.core.dependencies import (
    ActorContext,
    require_not_suspended,
    require_restricted_eligible,
)
from app.modules.safety.schemas import SafetyEventResponse
from app.modules.trusted_contacts.router import get_notification_adapter
from app.modules.walking_buddy.schemas import (
    WalkingBuddyAttachLocationRequest,
    WalkingBuddyMatchProposeRequest,
    WalkingBuddyMatchResponse,
    WalkingBuddyRequestCreate,
    WalkingBuddyRequestResponse,
)
from app.modules.walking_buddy.service import (
    attach_optional_location,
    cancel_match,
    consent_to_match,
    create_buddy_request,
    escalate_match_to_sos,
    find_candidates,
    list_my_buddy_matches,
    list_my_buddy_requests,
    propose_match,
    record_check_in,
)

walking_buddy_router = APIRouter(prefix="/walking-buddy", tags=["walking-buddy"])


@walking_buddy_router.get("/requests", response_model=list[WalkingBuddyRequestResponse])
async def get_my_route_requests(
    actor: Annotated[ActorContext, Depends(require_restricted_eligible)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[WalkingBuddyRequestResponse]:
    """List the caller's Walking Buddy route requests."""
    return await list_my_buddy_requests(db, user_id=actor.subject_id)


@walking_buddy_router.get("/matches", response_model=list[WalkingBuddyMatchResponse])
async def get_my_buddy_matches(
    actor: Annotated[ActorContext, Depends(require_restricted_eligible)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[WalkingBuddyMatchResponse]:
    """List Walking Buddy matches involving the caller."""
    return await list_my_buddy_matches(db, user_id=actor.subject_id)


@walking_buddy_router.post(
    "/requests",
    response_model=WalkingBuddyRequestResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_route_request(
    payload: WalkingBuddyRequestCreate,
    actor: Annotated[ActorContext, Depends(require_restricted_eligible)],
    _: Annotated[ActorContext, Depends(require_not_suspended)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> WalkingBuddyRequestResponse:
    """Create a Walking Buddy route request (requires Fayda demo + pledge + trusted contact)."""
    return await create_buddy_request(db, user_id=actor.subject_id, payload=payload)


@walking_buddy_router.get(
    "/requests/{request_id}/candidates",
    response_model=list[WalkingBuddyRequestResponse],
)
async def list_route_candidates(
    request_id: uuid.UUID,
    actor: Annotated[ActorContext, Depends(require_restricted_eligible)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[WalkingBuddyRequestResponse]:
    """Find compatible non-blocked Walking Buddy candidates."""
    return await find_candidates(db, request_id=request_id, user_id=actor.subject_id)


@walking_buddy_router.post(
    "/matches",
    response_model=WalkingBuddyMatchResponse,
    status_code=status.HTTP_201_CREATED,
)
async def propose_buddy_match(
    payload: WalkingBuddyMatchProposeRequest,
    actor: Annotated[ActorContext, Depends(require_restricted_eligible)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> WalkingBuddyMatchResponse:
    """Propose a match between two open Walking Buddy requests."""
    return await propose_match(
        db,
        user_id=actor.subject_id,
        my_request_id=payload.my_request_id,
        candidate_request_id=payload.candidate_request_id,
    )


@walking_buddy_router.post("/matches/{match_id}/consent", response_model=WalkingBuddyMatchResponse)
async def accept_buddy_match(
    match_id: uuid.UUID,
    actor: Annotated[ActorContext, Depends(require_restricted_eligible)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> WalkingBuddyMatchResponse:
    """Opt into a proposed Walking Buddy match (activates once both consent)."""
    return await consent_to_match(db, match_id=match_id, user_id=actor.subject_id)


@walking_buddy_router.post(
    "/matches/{match_id}/attach-location",
    response_model=WalkingBuddyMatchResponse,
)
async def link_location_to_match(
    match_id: uuid.UUID,
    payload: WalkingBuddyAttachLocationRequest,
    actor: Annotated[ActorContext, Depends(require_restricted_eligible)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> WalkingBuddyMatchResponse:
    """Optionally attach an active LocationShareSession to a Walking Buddy match."""
    return await attach_optional_location(
        db,
        match_id=match_id,
        user_id=actor.subject_id,
        location_session_id=payload.location_session_id,
    )


@walking_buddy_router.post("/matches/{match_id}/check-in", response_model=WalkingBuddyMatchResponse)
async def buddy_check_in(
    match_id: uuid.UUID,
    actor: Annotated[ActorContext, Depends(require_restricted_eligible)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> WalkingBuddyMatchResponse:
    """Record periodic safety check-in during an active walk."""
    return await record_check_in(db, match_id=match_id, user_id=actor.subject_id)


@walking_buddy_router.post("/matches/{match_id}/cancel", response_model=WalkingBuddyMatchResponse)
async def cancel_buddy_match(
    match_id: uuid.UUID,
    actor: Annotated[ActorContext, Depends(require_restricted_eligible)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> WalkingBuddyMatchResponse:
    """Cancel a proposed or active Walking Buddy match."""
    return await cancel_match(db, match_id=match_id, user_id=actor.subject_id)


@walking_buddy_router.post("/matches/{match_id}/escalate", response_model=SafetyEventResponse)
async def escalate_buddy_match(
    match_id: uuid.UUID,
    actor: Annotated[ActorContext, Depends(require_restricted_eligible)],
    db: Annotated[AsyncSession, Depends(get_db)],
    notifier: Annotated[NotificationAdapter, Depends(get_notification_adapter)],
) -> SafetyEventResponse:
    """Escalate an active Walking Buddy match to an SOS alert."""
    return await escalate_match_to_sos(
        db,
        match_id=match_id,
        user_id=actor.subject_id,
        notifier=notifier,
    )
