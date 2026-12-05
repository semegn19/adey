"""Resource Library and human verification API endpoints (F-06)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import (
    ActorContext,
    get_current_actor,
    get_optional_actor,
    require_registered_user,
    require_roles,
)
from app.core.i18n import pick_language
from app.modules.resources.schemas import (
    ResourceBookmarkResponse,
    ResourceCreateRequest,
    ResourceResponse,
    ResourceReviewRequest,
    ResourceUpdateRequest,
)
from app.modules.resources.service import (
    get_published_resource,
    list_bookmarked_resources,
    list_my_resources,
    list_published_resources,
    list_verifier_resources,
    review_resource,
    submit_resource,
    toggle_resource_bookmark,
    update_resource,
)

resources_router = APIRouter(prefix="/resources", tags=["resources"])
verifier_resources_router = APIRouter(prefix="/verifier/resources", tags=["human-verifier"])


@resources_router.get("", response_model=list[ResourceResponse])
async def browse_resources(
    db: Annotated[AsyncSession, Depends(get_db)],
    actor: Annotated[ActorContext | None, Depends(get_optional_actor)],
    lang: Annotated[str | None, Query()] = None,
    accept_language: Annotated[str | None, Header()] = None,
    category: Annotated[str | None, Query()] = None,
    tag: Annotated[str | None, Query()] = None,
    q: Annotated[str | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[ResourceResponse]:
    """Browse human-approved resources (accessible without an account)."""
    resolved_lang = pick_language(
        lang_param=lang,
        accept_language=accept_language,
        actor_lang=actor.preferred_lang if actor else None,
    )
    return await list_published_resources(
        db,
        lang=resolved_lang,
        category=category,
        tag=tag,
        q=q,
        limit=limit,
        offset=offset,
    )


@resources_router.get("/mine", response_model=list[ResourceResponse])
async def get_my_submitted_resources(
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    lang: Annotated[str | None, Query()] = None,
    accept_language: Annotated[str | None, Header()] = None,
) -> list[ResourceResponse]:
    """List resources/guides submitted by the current user across all statuses."""
    resolved_lang = pick_language(
        lang_param=lang,
        accept_language=accept_language,
        actor_lang=actor.preferred_lang,
    )
    return await list_my_resources(db, user_id=actor.subject_id, lang=resolved_lang)


@resources_router.get("/bookmarks", response_model=list[ResourceResponse])
async def get_my_bookmarked_resources(
    actor: Annotated[ActorContext, Depends(get_current_actor)],
    db: Annotated[AsyncSession, Depends(get_db)],
    lang: Annotated[str | None, Query()] = None,
    accept_language: Annotated[str | None, Header()] = None,
) -> list[ResourceResponse]:
    """List published resources bookmarked by the current user or guest."""
    resolved_lang = pick_language(
        lang_param=lang,
        accept_language=accept_language,
        actor_lang=actor.preferred_lang,
    )
    return await list_bookmarked_resources(db, actor=actor, lang=resolved_lang)


@resources_router.post("/{resource_id}/bookmark", response_model=ResourceBookmarkResponse)
async def toggle_my_resource_bookmark(
    resource_id: uuid.UUID,
    actor: Annotated[ActorContext, Depends(get_current_actor)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ResourceBookmarkResponse:
    """Bookmark or unbookmark a published resource for the current user or guest."""
    return await toggle_resource_bookmark(db, actor=actor, resource_id=resource_id)


@resources_router.get("/{resource_id}", response_model=ResourceResponse)
async def get_resource_detail(
    resource_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    actor: Annotated[ActorContext | None, Depends(get_optional_actor)],
    lang: Annotated[str | None, Query()] = None,
    accept_language: Annotated[str | None, Header()] = None,
) -> ResourceResponse:
    """View a published resource with provenance and verification date."""
    resolved_lang = pick_language(
        lang_param=lang,
        accept_language=accept_language,
        actor_lang=actor.preferred_lang if actor else None,
    )
    return await get_published_resource(db, resource_id=resource_id, lang=resolved_lang)


@resources_router.post(
    "",
    response_model=ResourceResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_resource_draft(
    payload: ResourceCreateRequest,
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ResourceResponse:
    """Submit a resource into pending_review; never publicly visible until approved."""
    return await submit_resource(db, actor=actor, payload=payload)


@resources_router.patch("/{resource_id}", response_model=ResourceResponse)
async def patch_resource(
    resource_id: uuid.UUID,
    payload: ResourceUpdateRequest,
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ResourceResponse:
    """Update or correct an existing resource."""
    return await update_resource(db, resource_id=resource_id, actor=actor, payload=payload)


@verifier_resources_router.get("", response_model=list[ResourceResponse])
async def get_resource_review_queue(
    _: Annotated[ActorContext, Depends(require_roles("human_verifier", "admin"))],
    db: Annotated[AsyncSession, Depends(get_db)],
    status_filter: Annotated[str | None, Query(alias="status")] = None,
) -> list[ResourceResponse]:
    """List resources awaiting review or already reviewed."""
    return await list_verifier_resources(db, status_filter=status_filter)


@verifier_resources_router.post("/{resource_id}/review", response_model=ResourceResponse)
async def review_submitted_resource(
    resource_id: uuid.UUID,
    payload: ResourceReviewRequest,
    actor: Annotated[ActorContext, Depends(require_roles("human_verifier", "admin"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ResourceResponse:
    """Approve, mark for correction, or withdraw a resource (FR-032, FR-033)."""
    return await review_resource(db, resource_id=resource_id, reviewer=actor, payload=payload)
