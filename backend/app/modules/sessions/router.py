"""Group Discussion & Video Session API endpoints (F-13)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import (
    ActorContext,
    get_optional_actor,
    require_not_suspended,
    require_registered_user,
    require_roles,
)
from app.core.i18n import pick_language
from app.modules.sessions.schemas import (
    GroupSessionCreateRequest,
    GroupSessionDetailResponse,
    GroupSessionSummaryResponse,
    ParticipantManageRequest,
)
from app.modules.sessions.service import (
    create_session,
    get_session_detail,
    list_sessions,
    manage_session_participant,
    register_for_session,
)

sessions_router = APIRouter(prefix="/sessions", tags=["group-sessions"])


@sessions_router.get("", response_model=list[GroupSessionSummaryResponse])
async def browse_group_sessions(
    db: Annotated[AsyncSession, Depends(get_db)],
    actor: Annotated[ActorContext | None, Depends(get_optional_actor)],
    lang: Annotated[str | None, Query()] = None,
    accept_language: Annotated[str | None, Header()] = None,
) -> list[GroupSessionSummaryResponse]:
    """List upcoming support sessions (meeting_url omitted, FR-132)."""
    resolved_lang = pick_language(
        lang_param=lang,
        accept_language=accept_language,
        actor_lang=actor.preferred_lang if actor else None,
    )
    return await list_sessions(db, actor=actor, lang=resolved_lang)


@sessions_router.post(
    "",
    response_model=GroupSessionDetailResponse,
    status_code=status.HTTP_201_CREATED,
)
async def schedule_group_session(
    payload: GroupSessionCreateRequest,
    actor: Annotated[ActorContext, Depends(require_not_suspended)],
    _: Annotated[ActorContext, Depends(require_roles("verified_professional"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> GroupSessionDetailResponse:
    """Verified professional schedules a session with an external meeting link."""
    return await create_session(
        db,
        host_user_id=actor.subject_id,
        payload=payload,
        lang=actor.preferred_lang,
    )


@sessions_router.get("/{session_id}", response_model=GroupSessionDetailResponse)
async def read_group_session(
    session_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    actor: Annotated[ActorContext | None, Depends(get_optional_actor)],
    lang: Annotated[str | None, Query()] = None,
    accept_language: Annotated[str | None, Header()] = None,
) -> GroupSessionDetailResponse:
    """Return session details; meeting_url included ONLY for host or eligible invitees."""
    resolved_lang = pick_language(
        lang_param=lang,
        accept_language=accept_language,
        actor_lang=actor.preferred_lang if actor else None,
    )
    return await get_session_detail(db, session_id=session_id, actor=actor, lang=resolved_lang)


@sessions_router.post("/{session_id}/register")
async def register_session_participant(
    session_id: uuid.UUID,
    actor: Annotated[ActorContext, Depends(require_not_suspended)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict[str, str]:
    """Register to join a group session."""
    return await register_for_session(db, session_id=session_id, user_id=actor.subject_id)


@sessions_router.post("/{session_id}/participants/{profile_id}/manage")
async def manage_participant(
    session_id: uuid.UUID,
    profile_id: uuid.UUID,
    payload: ParticipantManageRequest,
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict[str, str]:
    """Host invites, approves, or removes a participant (FR-133)."""
    return await manage_session_participant(
        db,
        session_id=session_id,
        host_user_id=actor.subject_id,
        target_profile_id=profile_id,
        action=payload.action,
    )
