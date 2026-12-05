"""Circles, Forum Discussions, Reporting, and Moderation API endpoints."""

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
from app.modules.community.schemas import (
    CircleCreateRequest,
    CircleMembershipResponse,
    CircleNotificationsUpdate,
    CircleResponse,
    ContentReportCreate,
    ContentReportResponse,
    ForumCommentCreateRequest,
    ForumCommentResponse,
    ForumPostCreateRequest,
    ForumPostLikeResponse,
    ForumPostResponse,
    ForumPostSaveResponse,
    ModerationCaseResponse,
    ModerationResolveRequest,
)
from app.modules.community.service import (
    create_circle,
    create_forum_comment,
    create_forum_post,
    delete_own_comment,
    delete_own_post,
    get_forum_post,
    join_circle,
    leave_circle,
    list_circle_posts,
    list_circles,
    list_moderation_cases,
    list_post_comments,
    list_recent_posts,
    resolve_moderation_case,
    submit_report,
    toggle_post_like,
    toggle_post_save,
    update_circle_notifications,
)

circles_router = APIRouter(prefix="/circles", tags=["circles"])
posts_router = APIRouter(prefix="/posts", tags=["community-forum"])
reports_router = APIRouter(prefix="/reports", tags=["moderation"])
moderator_router = APIRouter(prefix="/moderator", tags=["moderation"])


@circles_router.get("", response_model=list[CircleResponse])
async def browse_circles(
    db: Annotated[AsyncSession, Depends(get_db)],
    actor: Annotated[ActorContext | None, Depends(get_optional_actor)],
    lang: Annotated[str | None, Query()] = None,
    accept_language: Annotated[str | None, Header()] = None,
) -> list[CircleResponse]:
    """List Circles; Guests may view publicly readable Circles."""
    resolved_lang = pick_language(
        lang_param=lang,
        accept_language=accept_language,
        actor_lang=actor.preferred_lang if actor else None,
    )
    return await list_circles(db, actor=actor, lang=resolved_lang)


@circles_router.post("", response_model=CircleResponse, status_code=status.HTTP_201_CREATED)
async def create_topic_circle(
    payload: CircleCreateRequest,
    actor: Annotated[ActorContext, Depends(require_not_suspended)],
    db: Annotated[AsyncSession, Depends(get_db)],
    lang: Annotated[str | None, Query()] = None,
) -> CircleResponse:
    """Create a new topic-based Circle."""
    resolved_lang = pick_language(lang_param=lang, actor_lang=actor.preferred_lang)
    return await create_circle(db, actor=actor, payload=payload, lang=resolved_lang)


@circles_router.post("/{circle_id}/join", response_model=CircleMembershipResponse)
async def join_topic_circle(
    circle_id: uuid.UUID,
    actor: Annotated[ActorContext, Depends(require_not_suspended)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> CircleMembershipResponse:
    """Join an open Circle (or request approval if configured)."""
    return await join_circle(db, circle_id=circle_id, user_id=actor.subject_id)


@circles_router.post("/{circle_id}/leave", status_code=status.HTTP_204_NO_CONTENT)
async def leave_topic_circle(
    circle_id: uuid.UUID,
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> None:
    """Leave a Circle."""
    await leave_circle(db, circle_id=circle_id, user_id=actor.subject_id)


@circles_router.patch("/{circle_id}/notifications", response_model=CircleMembershipResponse)
async def configure_circle_notifications(
    circle_id: uuid.UUID,
    payload: CircleNotificationsUpdate,
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> CircleMembershipResponse:
    """Control notifications for a joined Circle (FR-263)."""
    return await update_circle_notifications(
        db,
        circle_id=circle_id,
        user_id=actor.subject_id,
        payload=payload,
    )


@circles_router.get("/{circle_id}/posts", response_model=list[ForumPostResponse])
async def get_circle_posts(
    circle_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    actor: Annotated[ActorContext | None, Depends(get_optional_actor)],
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[ForumPostResponse]:
    """Read visible forum posts inside a Circle (Guests allowed for open Circles)."""
    return await list_circle_posts(db, circle_id=circle_id, actor=actor, limit=limit, offset=offset)


@circles_router.post(
    "/{circle_id}/posts",
    response_model=ForumPostResponse,
    status_code=status.HTTP_201_CREATED,
)
async def publish_circle_post(
    circle_id: uuid.UUID,
    payload: ForumPostCreateRequest,
    actor: Annotated[ActorContext, Depends(require_not_suspended)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ForumPostResponse:
    """Publish a pseudonymous post in a joined Circle (FR-050, FR-052)."""
    return await create_forum_post(db, circle_id=circle_id, actor=actor, payload=payload)


@posts_router.get("", response_model=list[ForumPostResponse])
async def browse_recent_posts(
    db: Annotated[AsyncSession, Depends(get_db)],
    actor: Annotated[ActorContext | None, Depends(get_optional_actor)],
    circle_id: Annotated[uuid.UUID | None, Query()] = None,
    saved_only: Annotated[bool, Query()] = False,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[ForumPostResponse]:
    """List recent visible posts across readable Circles (Guests allowed for open Circles)."""
    return await list_recent_posts(
        db,
        actor=actor,
        circle_id=circle_id,
        saved_only=saved_only,
        limit=limit,
        offset=offset,
    )


@posts_router.get("/{post_id}", response_model=ForumPostResponse)
async def read_forum_post(
    post_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    actor: Annotated[ActorContext | None, Depends(get_optional_actor)],
) -> ForumPostResponse:
    """View a single visible post (Guests allowed for open Circles)."""
    return await get_forum_post(db, post_id=post_id, actor=actor)


@posts_router.get("/{post_id}/comments", response_model=list[ForumCommentResponse])
async def read_post_comments(
    post_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    actor: Annotated[ActorContext | None, Depends(get_optional_actor)],
) -> list[ForumCommentResponse]:
    """View comments on a post (Guests allowed for open Circles)."""
    return await list_post_comments(db, post_id=post_id, actor=actor)


@posts_router.post(
    "/{post_id}/comments",
    response_model=ForumCommentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def add_post_comment(
    post_id: uuid.UUID,
    payload: ForumCommentCreateRequest,
    actor: Annotated[ActorContext, Depends(require_not_suspended)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ForumCommentResponse:
    """Reply to a post or comment pseudonymously."""
    return await create_forum_comment(db, post_id=post_id, actor=actor, payload=payload)


@posts_router.post("/{post_id}/like", response_model=ForumPostLikeResponse)
async def toggle_like_on_post(
    post_id: uuid.UUID,
    actor: Annotated[ActorContext, Depends(require_not_suspended)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ForumPostLikeResponse:
    """Toggle support/like on a Circle post."""
    return await toggle_post_like(db, post_id=post_id, actor=actor)


@posts_router.post("/{post_id}/save", response_model=ForumPostSaveResponse)
async def toggle_save_on_post(
    post_id: uuid.UUID,
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ForumPostSaveResponse:
    """Toggle personal saved bookmark on a readable Circle post."""
    return await toggle_post_save(db, post_id=post_id, actor=actor)


@posts_router.delete("/{post_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_own_post(
    post_id: uuid.UUID,
    actor: Annotated[ActorContext, Depends(require_not_suspended)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> None:
    """Allow an author to remove their own post."""
    await delete_own_post(db, post_id=post_id, actor=actor)


@posts_router.delete(
    "/{post_id}/comments/{comment_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def remove_own_comment(
    post_id: uuid.UUID,
    comment_id: uuid.UUID,
    actor: Annotated[ActorContext, Depends(require_not_suspended)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> None:
    """Allow an author to remove their own comment."""
    await delete_own_comment(db, post_id=post_id, comment_id=comment_id, actor=actor)


@reports_router.post("", response_model=ContentReportResponse, status_code=status.HTTP_201_CREATED)
async def report_content(
    payload: ContentReportCreate,
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ContentReportResponse:
    """Report unsafe content or behaviour across Circles, forum, educational, or chat (FR-262)."""
    return await submit_report(db, actor=actor, payload=payload)


@moderator_router.get("/cases", response_model=list[ModerationCaseResponse])
async def get_moderation_queue(
    _: Annotated[ActorContext, Depends(require_roles("moderator", "admin"))],
    db: Annotated[AsyncSession, Depends(get_db)],
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    priority: Annotated[str | None, Query()] = None,
) -> list[ModerationCaseResponse]:
    """View human moderation queue with user reports and advisory flags (FR-055, FR-056)."""
    return await list_moderation_cases(db, status_filter=status_filter, priority_filter=priority)


@moderator_router.post("/cases/{case_id}/resolve", response_model=ModerationCaseResponse)
async def resolve_case(
    case_id: uuid.UUID,
    payload: ModerationResolveRequest,
    actor: Annotated[ActorContext, Depends(require_roles("moderator", "admin"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ModerationCaseResponse:
    """Resolve case and optionally enforce 3-strike progressive action (warn -> suspend -> ban)."""
    return await resolve_moderation_case(db, case_id=case_id, moderator=actor, payload=payload)
