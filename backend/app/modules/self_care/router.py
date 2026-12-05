"""Self-Care Feed (F-19) and Relationship Self-Assessment (F-16) API endpoints."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import (
    ActorContext,
    get_current_actor,
    get_optional_actor,
    require_roles,
)
from app.core.i18n import pick_language
from app.modules.self_care.schemas import (
    MoodCheckInRequest,
    MoodCheckInResponse,
    MoodHistoryResponse,
    SavedAssessmentResponse,
    SelfAssessmentEvaluateRequest,
    SelfAssessmentEvaluateResponse,
    SelfAssessmentTemplateResponse,
    SelfCareCreateRequest,
    SelfCareItemResponse,
)
from app.modules.self_care.service import (
    create_self_care_item,
    delete_saved_assessment,
    evaluate_assessment,
    get_current_assessment,
    get_mood_history,
    list_saved_assessments,
    list_self_care_feed,
    record_mood_checkin,
)

self_care_router = APIRouter(prefix="/self-care", tags=["self-care"])
admin_self_care_router = APIRouter(prefix="/admin/self-care", tags=["admin"])
assessment_router = APIRouter(prefix="/self-assessment", tags=["self-assessment"])


@self_care_router.get("/feed", response_model=list[SelfCareItemResponse])
async def get_self_care_feed(
    db: Annotated[AsyncSession, Depends(get_db)],
    actor: Annotated[ActorContext | None, Depends(get_optional_actor)],
    lang: Annotated[str | None, Query()] = None,
    accept_language: Annotated[str | None, Header()] = None,
    item_type: Annotated[str | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[SelfCareItemResponse]:
    """Supportive, non-distressing self-care home feed (FR-190, FR-191)."""
    resolved_lang = pick_language(
        lang_param=lang,
        accept_language=accept_language,
        actor_lang=actor.preferred_lang if actor else None,
    )
    return await list_self_care_feed(
        db,
        lang=resolved_lang,
        item_type=item_type,
        limit=limit,
        offset=offset,
    )


@self_care_router.get("/mood", response_model=MoodHistoryResponse)
async def fetch_my_mood_history(
    actor: Annotated[ActorContext, Depends(get_current_actor)],
    db: Annotated[AsyncSession, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=50)] = 10,
) -> MoodHistoryResponse:
    """Return the current user's or guest's recent mood check-ins."""
    return await get_mood_history(db, actor=actor, limit=limit)


@self_care_router.post(
    "/mood",
    response_model=MoodCheckInResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_mood_checkin(
    payload: MoodCheckInRequest,
    actor: Annotated[ActorContext, Depends(get_current_actor)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> MoodCheckInResponse:
    """Record a daily mood check-in for the authenticated user or guest."""
    return await record_mood_checkin(db, actor=actor, payload=payload)


@admin_self_care_router.post(
    "",
    response_model=SelfCareItemResponse,
    status_code=status.HTTP_201_CREATED,
)
async def add_self_care_item(
    payload: SelfCareCreateRequest,
    _: Annotated[ActorContext, Depends(require_roles("admin", "moderator"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SelfCareItemResponse:
    """Create a self-care feed item."""
    return await create_self_care_item(db, payload=payload)


@assessment_router.get("/current", response_model=SelfAssessmentTemplateResponse)
async def fetch_current_assessment(
    db: Annotated[AsyncSession, Depends(get_db)],
    actor: Annotated[ActorContext | None, Depends(get_optional_actor)],
    lang: Annotated[str | None, Query()] = None,
    accept_language: Annotated[str | None, Header()] = None,
) -> SelfAssessmentTemplateResponse:
    """Fetch informational self-reflection checklist with non-diagnostic disclaimer (FR-161)."""
    resolved_lang = pick_language(
        lang_param=lang,
        accept_language=accept_language,
        actor_lang=actor.preferred_lang if actor else None,
    )
    return await get_current_assessment(db, lang=resolved_lang)


@assessment_router.post("/evaluate", response_model=SelfAssessmentEvaluateResponse)
async def submit_assessment_evaluation(
    payload: SelfAssessmentEvaluateRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    actor: Annotated[ActorContext | None, Depends(get_optional_actor)],
    lang: Annotated[str | None, Query()] = None,
    accept_language: Annotated[str | None, Header()] = None,
) -> SelfAssessmentEvaluateResponse:
    """Evaluate self-reflection checklist (stateless by default; consent-gated if save=true)."""
    resolved_lang = pick_language(
        lang_param=lang,
        accept_language=accept_language,
        actor_lang=actor.preferred_lang if actor else None,
    )
    return await evaluate_assessment(db, actor=actor, lang=resolved_lang, payload=payload)


@assessment_router.get("/history", response_model=list[SavedAssessmentResponse])
async def get_saved_assessments(
    actor: Annotated[ActorContext, Depends(get_current_actor)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[SavedAssessmentResponse]:
    """View reflections that the current user or guest explicitly chose to save."""
    return await list_saved_assessments(db, actor=actor)


@assessment_router.delete("/history/{record_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_saved_assessment(
    record_id: uuid.UUID,
    actor: Annotated[ActorContext, Depends(get_current_actor)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> None:
    """Delete a saved self-assessment reflection."""
    await delete_saved_assessment(db, record_id=record_id, actor=actor)
