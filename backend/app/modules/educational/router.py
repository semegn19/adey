"""Professional Educational Content API endpoints (F-17)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import (
    ActorContext,
    get_optional_actor,
    require_not_suspended,
    require_roles,
)
from app.core.i18n import pick_language
from app.modules.educational.schemas import (
    EducationalContentResponse,
    EducationalCreateRequest,
    EducationalReviewRequest,
    EducationalUpdateRequest,
)
from app.modules.educational.service import (
    create_educational_content,
    get_published_educational,
    list_educational_review_queue,
    list_my_educational_content,
    list_published_educational,
    review_educational_content,
    update_educational_content,
)

educational_router = APIRouter(prefix="/educational", tags=["educational"])
verifier_educational_router = APIRouter(prefix="/verifier/educational", tags=["human-verifier"])


@educational_router.get("", response_model=list[EducationalContentResponse])
async def browse_educational_content(
    db: Annotated[AsyncSession, Depends(get_db)],
    actor: Annotated[ActorContext | None, Depends(get_optional_actor)],
    lang: Annotated[str | None, Query()] = None,
    accept_language: Annotated[str | None, Header()] = None,
    tag: Annotated[str | None, Query()] = None,
    media_type: Annotated[str | None, Query()] = None,
    q: Annotated[str | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[EducationalContentResponse]:
    """Browse approved educational content with verified author & organization info (FR-171)."""
    resolved_lang = pick_language(
        lang_param=lang,
        accept_language=accept_language,
        actor_lang=actor.preferred_lang if actor else None,
    )
    return await list_published_educational(
        db,
        lang=resolved_lang,
        tag=tag,
        media_type=media_type,
        q=q,
        limit=limit,
        offset=offset,
    )


@educational_router.get("/mine", response_model=list[EducationalContentResponse])
async def get_my_educational_content(
    actor: Annotated[ActorContext, Depends(require_roles("verified_professional"))],
    db: Annotated[AsyncSession, Depends(get_db)],
    lang: Annotated[str | None, Query()] = None,
    accept_language: Annotated[str | None, Header()] = None,
) -> list[EducationalContentResponse]:
    """List educational guides authored by the signed-in professional across all statuses."""
    resolved_lang = pick_language(
        lang_param=lang,
        accept_language=accept_language,
        actor_lang=actor.preferred_lang,
    )
    return await list_my_educational_content(db, user_id=actor.subject_id, lang=resolved_lang)


@educational_router.get("/{content_id}", response_model=EducationalContentResponse)
async def get_educational_detail(
    content_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    actor: Annotated[ActorContext | None, Depends(get_optional_actor)],
    lang: Annotated[str | None, Query()] = None,
    accept_language: Annotated[str | None, Header()] = None,
) -> EducationalContentResponse:
    """Read a published educational item."""
    resolved_lang = pick_language(
        lang_param=lang,
        accept_language=accept_language,
        actor_lang=actor.preferred_lang if actor else None,
    )
    return await get_published_educational(db, content_id=content_id, lang=resolved_lang)


@educational_router.post(
    "",
    response_model=EducationalContentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def submit_educational_content(
    payload: EducationalCreateRequest,
    actor: Annotated[ActorContext, Depends(require_not_suspended)],
    _: Annotated[ActorContext, Depends(require_roles("verified_professional"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> EducationalContentResponse:
    """Submit professional educational content into pending_review (FR-170, FR-172)."""
    return await create_educational_content(db, actor=actor, payload=payload)


@educational_router.patch("/{content_id}", response_model=EducationalContentResponse)
async def edit_educational_content(
    content_id: uuid.UUID,
    payload: EducationalUpdateRequest,
    actor: Annotated[ActorContext, Depends(require_not_suspended)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> EducationalContentResponse:
    """Correct or unpublish educational content (FR-173)."""
    return await update_educational_content(
        db,
        content_id=content_id,
        actor=actor,
        payload=payload,
    )


@verifier_educational_router.get("", response_model=list[EducationalContentResponse])
async def get_educational_review_queue(
    _: Annotated[ActorContext, Depends(require_roles("human_verifier", "moderator", "admin"))],
    db: Annotated[AsyncSession, Depends(get_db)],
    status_filter: Annotated[str | None, Query(alias="status")] = None,
) -> list[EducationalContentResponse]:
    """List educational content awaiting editorial approval."""
    return await list_educational_review_queue(db, status_filter=status_filter)


@verifier_educational_router.post("/{content_id}/review", response_model=EducationalContentResponse)
async def review_submitted_educational(
    content_id: uuid.UUID,
    payload: EducationalReviewRequest,
    actor: Annotated[ActorContext, Depends(require_roles("human_verifier", "moderator", "admin"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> EducationalContentResponse:
    """Approve, request correction, or unpublish professional content (FR-172, FR-173)."""
    return await review_educational_content(
        db,
        content_id=content_id,
        reviewer=actor,
        payload=payload,
    )
