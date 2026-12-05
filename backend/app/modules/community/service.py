"""Community Circles, Forum Discussions, Reporting & 3-Strike Moderation service."""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import desc, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.dependencies import ActorContext
from app.core.exceptions import AppError, ConflictError, ForbiddenError, NotFoundError
from app.core.i18n import resolve_i18n
from app.modules.auth.models import PublicProfile, RefreshToken, UserAccount
from app.modules.community.models import (
    Circle,
    CircleMembership,
    ContentReport,
    ForumComment,
    ForumPost,
    ForumPostLike,
    ForumPostSave,
    ModerationCase,
    ModerationFlag,
)
from app.modules.community.moderation_rules import analyze_text_for_advisory_flags
from app.modules.community.schemas import (
    AuthorPublicBadge,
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
    ModerationFlagView,
    ModerationResolveRequest,
)
from app.modules.educational.models import EducationalContent
from app.modules.messaging.models import Message
from app.modules.verification.models import ProfessionalProfile


async def _build_author_map(
    db: AsyncSession,
    profile_ids: list[uuid.UUID],
    prof_ids: list[uuid.UUID],
) -> dict[tuple[uuid.UUID, uuid.UUID | None], AuthorPublicBadge]:
    if not profile_ids:
        return {}
    profiles = (
        await db.execute(select(PublicProfile).where(PublicProfile.id.in_(set(profile_ids))))
    ).scalars().all()
    prof_map_by_id: dict[uuid.UUID, ProfessionalProfile] = {}
    if prof_ids:
        profs = (
            await db.execute(
                select(ProfessionalProfile).where(
                    ProfessionalProfile.id.in_(set(prof_ids)),
                    ProfessionalProfile.verification_status == "approved",
                )
            )
        ).scalars().all()
        prof_map_by_id = {p.id: p for p in profs}

    profile_by_id = {p.id: p for p in profiles}
    result: dict[tuple[uuid.UUID, uuid.UUID | None], AuthorPublicBadge] = {}
    for pid, prof_id in zip(profile_ids, prof_ids, strict=True):
        profile = profile_by_id[pid]
        prof = prof_map_by_id.get(prof_id) if prof_id else None
        result[(pid, prof_id)] = AuthorPublicBadge(
            profile_id=profile.id,
            pseudonym_handle=profile.pseudonym_handle,
            avatar_seed=profile.avatar_seed,
            verified_professional_specialty=prof.specialty if prof else None,
        )
    return result


async def _record_advisory_flags(
    db: AsyncSession,
    *,
    target_type: str,
    target_id: uuid.UUID,
    text: str,
) -> None:
    """Create advisory ModerationFlags (FR-055: never auto-hides or decides) and open a case."""
    findings = analyze_text_for_advisory_flags(text)
    if not findings:
        return

    highest = "high" if any(lvl == "high" for lvl, _ in findings) else "normal"
    for risk_level, reason in findings:
        db.add(
            ModerationFlag(
                target_type=target_type,
                target_id=target_id,
                source="automated_rule",
                is_advisory=True,
                risk_level=risk_level,
                reason=reason,
            )
        )

    existing_case = (
        await db.execute(
            select(ModerationCase).where(
                ModerationCase.target_type == target_type,
                ModerationCase.target_id == target_id,
                ModerationCase.status.in_(["open", "in_review"]),
            )
        )
    ).scalar_one_or_none()
    if existing_case is None:
        db.add(
            ModerationCase(
                target_type=target_type,
                target_id=target_id,
                status="open",
                priority=highest,
            )
        )
    elif highest == "high":
        existing_case.priority = "high"


async def list_circles(
    db: AsyncSession,
    *,
    actor: ActorContext | None,
    lang: str,
) -> list[CircleResponse]:
    circles = (await db.execute(select(Circle).order_by(Circle.created_at))).scalars().all()
    memberships: dict[uuid.UUID, CircleMembership] = {}
    if actor and actor.subject_type == "user":
        rows = (
            await db.execute(
                select(CircleMembership).where(
                    CircleMembership.user_id == actor.subject_id,
                    CircleMembership.status == "active",
                )
            )
        ).scalars().all()
        memberships = {m.circle_id: m for m in rows}

    results: list[CircleResponse] = []
    for c in circles:
        mem = memberships.get(c.id)
        if not c.is_public_readable and mem is None:
            continue
        results.append(
            CircleResponse(
                id=c.id,
                slug=c.slug,
                name=resolve_i18n(c.name_i18n, requested_lang=lang),
                description=resolve_i18n(c.description_i18n, requested_lang=lang),
                membership_policy=c.membership_policy,
                is_public_readable=c.is_public_readable,
                has_assigned_moderator=c.has_assigned_moderator,
                is_member=mem is not None,
                notifications_enabled=mem.notifications_enabled if mem else None,
                digest_mode=mem.digest_mode if mem else None,
            )
        )
    return results


async def create_circle(
    db: AsyncSession,
    *,
    actor: ActorContext,
    payload: CircleCreateRequest,
    lang: str,
) -> CircleResponse:
    exists = (
        await db.execute(select(Circle.id).where(Circle.slug == payload.slug))
    ).scalar_one_or_none()
    if exists is not None:
        raise ConflictError("A Circle with this slug already exists.")

    circle = Circle(
        slug=payload.slug,
        name_i18n=payload.name_i18n,
        description_i18n=payload.description_i18n,
        membership_policy=payload.membership_policy,
        is_public_readable=payload.is_public_readable,
        has_assigned_moderator=payload.has_assigned_moderator,
        created_by_user_id=actor.subject_id,
    )
    db.add(circle)
    await db.flush()

    membership = CircleMembership(
        circle_id=circle.id,
        user_id=actor.subject_id,
        status="active",
        notifications_enabled=True,
        digest_mode="instant",
    )
    db.add(membership)
    await db.commit()
    await db.refresh(circle)
    return CircleResponse(
        id=circle.id,
        slug=circle.slug,
        name=resolve_i18n(circle.name_i18n, requested_lang=lang),
        description=resolve_i18n(circle.description_i18n, requested_lang=lang),
        membership_policy=circle.membership_policy,
        is_public_readable=circle.is_public_readable,
        has_assigned_moderator=circle.has_assigned_moderator,
        is_member=True,
        notifications_enabled=True,
        digest_mode="instant",
    )


async def join_circle(
    db: AsyncSession,
    *,
    circle_id: uuid.UUID,
    user_id: uuid.UUID,
) -> CircleMembershipResponse:
    circle = (await db.execute(select(Circle).where(Circle.id == circle_id))).scalar_one_or_none()
    if circle is None:
        raise NotFoundError("Circle not found.")

    existing = (
        await db.execute(
            select(CircleMembership).where(
                CircleMembership.circle_id == circle_id,
                CircleMembership.user_id == user_id,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        if existing.status == "banned":
            raise ForbiddenError("You are banned from this Circle.")
        return CircleMembershipResponse(
            circle_id=existing.circle_id,
            status=existing.status,
            notifications_enabled=existing.notifications_enabled,
            digest_mode=existing.digest_mode,
            joined_at=existing.joined_at,
        )

    if circle.membership_policy == "invite":
        raise ForbiddenError("This Circle is invite-only.")

    mem_status = "active" if circle.membership_policy == "open" else "pending"
    mem = CircleMembership(
        circle_id=circle.id,
        user_id=user_id,
        status=mem_status,
    )
    db.add(mem)
    await db.commit()
    await db.refresh(mem)
    return CircleMembershipResponse(
        circle_id=mem.circle_id,
        status=mem.status,
        notifications_enabled=mem.notifications_enabled,
        digest_mode=mem.digest_mode,
        joined_at=mem.joined_at,
    )


async def leave_circle(
    db: AsyncSession,
    *,
    circle_id: uuid.UUID,
    user_id: uuid.UUID,
) -> None:
    mem = (
        await db.execute(
            select(CircleMembership).where(
                CircleMembership.circle_id == circle_id,
                CircleMembership.user_id == user_id,
            )
        )
    ).scalar_one_or_none()
    if mem is None:
        raise NotFoundError("Circle membership not found.")
    if mem.status == "banned":
        raise ForbiddenError("Banned memberships cannot be cleared by leaving.")
    await db.delete(mem)
    await db.commit()


async def update_circle_notifications(
    db: AsyncSession,
    *,
    circle_id: uuid.UUID,
    user_id: uuid.UUID,
    payload: CircleNotificationsUpdate,
) -> CircleMembershipResponse:
    mem = (
        await db.execute(
            select(CircleMembership).where(
                CircleMembership.circle_id == circle_id,
                CircleMembership.user_id == user_id,
                CircleMembership.status == "active",
            )
        )
    ).scalar_one_or_none()
    if mem is None:
        raise NotFoundError("Active Circle membership not found.")

    mem.notifications_enabled = payload.notifications_enabled
    mem.digest_mode = payload.digest_mode
    await db.commit()
    await db.refresh(mem)
    return CircleMembershipResponse(
        circle_id=mem.circle_id,
        status=mem.status,
        notifications_enabled=mem.notifications_enabled,
        digest_mode=mem.digest_mode,
        joined_at=mem.joined_at,
    )


async def _ensure_circle_readable(
    db: AsyncSession,
    *,
    circle_id: uuid.UUID,
    actor: ActorContext | None,
) -> Circle:
    circle = (await db.execute(select(Circle).where(Circle.id == circle_id))).scalar_one_or_none()
    if circle is None:
        raise NotFoundError("Circle not found.")
    if circle.is_public_readable:
        return circle
    if actor is None or actor.subject_type != "user":
        raise ForbiddenError("Membership is required to view this Circle.")
    mem = (
        await db.execute(
            select(CircleMembership).where(
                CircleMembership.circle_id == circle_id,
                CircleMembership.user_id == actor.subject_id,
                CircleMembership.status == "active",
            )
        )
    ).scalar_one_or_none()
    if mem is None:
        raise ForbiddenError("Active membership is required to view this Circle.")
    return circle


async def _build_post_engagement(
    db: AsyncSession,
    post_ids: list[uuid.UUID],
    actor: ActorContext | None,
) -> tuple[dict[uuid.UUID, int], set[uuid.UUID], set[uuid.UUID], dict[uuid.UUID, int]]:
    if not post_ids:
        return {}, set(), set(), {}
    like_rows = (
        await db.execute(
            select(ForumPostLike.post_id, func.count(ForumPostLike.id))
            .where(ForumPostLike.post_id.in_(post_ids))
            .group_by(ForumPostLike.post_id)
        )
    ).all()
    like_counts = {pid: int(cnt) for pid, cnt in like_rows}

    liked_ids: set[uuid.UUID] = set()
    saved_ids: set[uuid.UUID] = set()
    if actor and actor.subject_type == "user":
        liked_ids = set(
            (
                await db.execute(
                    select(ForumPostLike.post_id).where(
                        ForumPostLike.post_id.in_(post_ids),
                        ForumPostLike.user_id == actor.subject_id,
                    )
                )
            )
            .scalars()
            .all()
        )
        saved_ids = set(
            (
                await db.execute(
                    select(ForumPostSave.post_id).where(
                        ForumPostSave.post_id.in_(post_ids),
                        ForumPostSave.user_id == actor.subject_id,
                    )
                )
            )
            .scalars()
            .all()
        )

    comment_rows = (
        await db.execute(
            select(ForumComment.post_id, func.count(ForumComment.id))
            .where(
                ForumComment.post_id.in_(post_ids),
                ForumComment.visibility_status == "visible",
            )
            .group_by(ForumComment.post_id)
        )
    ).all()
    comment_counts = {pid: int(cnt) for pid, cnt in comment_rows}
    return like_counts, liked_ids, saved_ids, comment_counts


async def _hydrate_posts(
    db: AsyncSession,
    rows: list[ForumPost],
    actor: ActorContext | None,
) -> list[ForumPostResponse]:
    authors = await _build_author_map(
        db,
        [r.author_profile_id for r in rows],
        [r.author_professional_id for r in rows],
    )
    like_counts, liked_ids, saved_ids, comment_counts = await _build_post_engagement(
        db,
        [r.id for r in rows],
        actor,
    )
    return [
        ForumPostResponse(
            id=r.id,
            circle_id=r.circle_id,
            author=authors[(r.author_profile_id, r.author_professional_id)],
            title=r.title,
            body=r.body,
            visibility_status=r.visibility_status,
            like_count=like_counts.get(r.id, 0),
            liked_by_me=r.id in liked_ids,
            saved_by_me=r.id in saved_ids,
            comment_count=comment_counts.get(r.id, 0),
            created_at=r.created_at,
            updated_at=r.updated_at,
        )
        for r in rows
    ]


async def list_circle_posts(
    db: AsyncSession,
    *,
    circle_id: uuid.UUID,
    actor: ActorContext | None,
    limit: int = 25,
    offset: int = 0,
) -> list[ForumPostResponse]:
    await _ensure_circle_readable(db, circle_id=circle_id, actor=actor)
    rows = list(
        (
            await db.execute(
                select(ForumPost)
                .where(
                    ForumPost.circle_id == circle_id,
                    ForumPost.visibility_status == "visible",
                )
                .order_by(desc(ForumPost.created_at))
                .offset(offset)
                .limit(limit)
            )
        )
        .scalars()
        .all()
    )
    return await _hydrate_posts(db, rows, actor)


async def list_recent_posts(
    db: AsyncSession,
    *,
    actor: ActorContext | None,
    circle_id: uuid.UUID | None = None,
    saved_only: bool = False,
    limit: int = 25,
    offset: int = 0,
) -> list[ForumPostResponse]:
    """List recent visible posts across readable Circles (or filtered by Circle / saved)."""
    if saved_only and (actor is None or actor.subject_type != "user"):
        return []

    if circle_id is not None and not saved_only:
        return await list_circle_posts(
            db,
            circle_id=circle_id,
            actor=actor,
            limit=limit,
            offset=offset,
        )

    if circle_id is not None:
        await _ensure_circle_readable(db, circle_id=circle_id, actor=actor)

    member_circle_ids: list[uuid.UUID] = []
    if actor and actor.subject_type == "user":
        member_circle_ids = list(
            (
                await db.execute(
                    select(CircleMembership.circle_id).where(
                        CircleMembership.user_id == actor.subject_id,
                        CircleMembership.status == "active",
                    )
                )
            )
            .scalars()
            .all()
        )

    visibility_filter = (
        or_(Circle.is_public_readable.is_(True), Circle.id.in_(member_circle_ids))
        if member_circle_ids
        else Circle.is_public_readable.is_(True)
    )
    stmt = (
        select(ForumPost)
        .join(Circle, Circle.id == ForumPost.circle_id)
        .where(
            ForumPost.visibility_status == "visible",
            visibility_filter,
        )
    )
    if circle_id is not None:
        stmt = stmt.where(ForumPost.circle_id == circle_id)
    if saved_only and actor is not None:
        stmt = stmt.join(
            ForumPostSave,
            ForumPostSave.post_id == ForumPost.id,
        ).where(ForumPostSave.user_id == actor.subject_id)

    rows = list(
        (
            await db.execute(
                stmt.order_by(desc(ForumPost.created_at)).offset(offset).limit(limit)
            )
        )
        .scalars()
        .all()
    )
    return await _hydrate_posts(db, rows, actor)


async def create_forum_post(
    db: AsyncSession,
    *,
    circle_id: uuid.UUID,
    actor: ActorContext,
    payload: ForumPostCreateRequest,
) -> ForumPostResponse:
    mem = (
        await db.execute(
            select(CircleMembership).where(
                CircleMembership.circle_id == circle_id,
                CircleMembership.user_id == actor.subject_id,
                CircleMembership.status == "active",
            )
        )
    ).scalar_one_or_none()
    if mem is None:
        raise ForbiddenError("Join this Circle before posting.")

    profile = (
        await db.execute(select(PublicProfile).where(PublicProfile.user_id == actor.subject_id))
    ).scalar_one()
    prof = (
        await db.execute(
            select(ProfessionalProfile).where(
                ProfessionalProfile.user_id == actor.subject_id,
                ProfessionalProfile.verification_status == "approved",
            )
        )
    ).scalar_one_or_none()

    post = ForumPost(
        circle_id=circle_id,
        author_profile_id=profile.id,
        author_professional_id=prof.id if prof else None,
        title=payload.title.strip(),
        body=payload.body.strip(),
        visibility_status="visible",
    )
    db.add(post)
    await db.flush()

    await _record_advisory_flags(
        db,
        target_type="post",
        target_id=post.id,
        text=f"{post.title}\n{post.body}",
    )
    await db.commit()
    await db.refresh(post)

    return ForumPostResponse(
        id=post.id,
        circle_id=post.circle_id,
        author=AuthorPublicBadge(
            profile_id=profile.id,
            pseudonym_handle=profile.pseudonym_handle,
            avatar_seed=profile.avatar_seed,
            verified_professional_specialty=prof.specialty if prof else None,
        ),
        title=post.title,
        body=post.body,
        visibility_status=post.visibility_status,
        created_at=post.created_at,
        updated_at=post.updated_at,
    )


async def get_forum_post(
    db: AsyncSession,
    *,
    post_id: uuid.UUID,
    actor: ActorContext | None,
) -> ForumPostResponse:
    post = (
        await db.execute(
            select(ForumPost).where(
                ForumPost.id == post_id,
                ForumPost.visibility_status == "visible",
            )
        )
    ).scalar_one_or_none()
    if post is None:
        raise NotFoundError("Post not found.")
    await _ensure_circle_readable(db, circle_id=post.circle_id, actor=actor)
    authors = await _build_author_map(
        db,
        [post.author_profile_id],
        [post.author_professional_id],
    )
    like_counts, liked_ids, saved_ids, comment_counts = await _build_post_engagement(
        db,
        [post.id],
        actor,
    )
    return ForumPostResponse(
        id=post.id,
        circle_id=post.circle_id,
        author=authors[(post.author_profile_id, post.author_professional_id)],
        title=post.title,
        body=post.body,
        visibility_status=post.visibility_status,
        like_count=like_counts.get(post.id, 0),
        liked_by_me=post.id in liked_ids,
        saved_by_me=post.id in saved_ids,
        comment_count=comment_counts.get(post.id, 0),
        created_at=post.created_at,
        updated_at=post.updated_at,
    )


async def list_post_comments(
    db: AsyncSession,
    *,
    post_id: uuid.UUID,
    actor: ActorContext | None,
) -> list[ForumCommentResponse]:
    post = (
        await db.execute(
            select(ForumPost).where(
                ForumPost.id == post_id,
                ForumPost.visibility_status == "visible",
            )
        )
    ).scalar_one_or_none()
    if post is None:
        raise NotFoundError("Post not found.")
    await _ensure_circle_readable(db, circle_id=post.circle_id, actor=actor)

    rows = (
        await db.execute(
            select(ForumComment)
            .where(
                ForumComment.post_id == post_id,
                ForumComment.visibility_status == "visible",
            )
            .order_by(ForumComment.created_at)
        )
    ).scalars().all()
    authors = await _build_author_map(
        db,
        [r.author_profile_id for r in rows],
        [r.author_professional_id for r in rows],
    )
    return [
        ForumCommentResponse(
            id=r.id,
            post_id=r.post_id,
            parent_comment_id=r.parent_comment_id,
            author=authors[(r.author_profile_id, r.author_professional_id)],
            body=r.body,
            visibility_status=r.visibility_status,
            created_at=r.created_at,
        )
        for r in rows
    ]


async def create_forum_comment(
    db: AsyncSession,
    *,
    post_id: uuid.UUID,
    actor: ActorContext,
    payload: ForumCommentCreateRequest,
) -> ForumCommentResponse:
    post = (
        await db.execute(
            select(ForumPost).where(
                ForumPost.id == post_id,
                ForumPost.visibility_status == "visible",
            )
        )
    ).scalar_one_or_none()
    if post is None:
        raise NotFoundError("Post not found.")

    mem = (
        await db.execute(
            select(CircleMembership).where(
                CircleMembership.circle_id == post.circle_id,
                CircleMembership.user_id == actor.subject_id,
                CircleMembership.status == "active",
            )
        )
    ).scalar_one_or_none()
    if mem is None:
        raise ForbiddenError("Join this Circle before commenting.")

    if payload.parent_comment_id is not None:
        parent = (
            await db.execute(
                select(ForumComment.id).where(
                    ForumComment.id == payload.parent_comment_id,
                    ForumComment.post_id == post_id,
                )
            )
        ).scalar_one_or_none()
        if parent is None:
            raise NotFoundError("Parent comment not found in this thread.")

    profile = (
        await db.execute(select(PublicProfile).where(PublicProfile.user_id == actor.subject_id))
    ).scalar_one()
    prof = (
        await db.execute(
            select(ProfessionalProfile).where(
                ProfessionalProfile.user_id == actor.subject_id,
                ProfessionalProfile.verification_status == "approved",
            )
        )
    ).scalar_one_or_none()

    comment = ForumComment(
        post_id=post.id,
        parent_comment_id=payload.parent_comment_id,
        author_profile_id=profile.id,
        author_professional_id=prof.id if prof else None,
        body=payload.body.strip(),
        visibility_status="visible",
    )
    db.add(comment)
    await db.flush()

    await _record_advisory_flags(
        db,
        target_type="comment",
        target_id=comment.id,
        text=comment.body,
    )
    await db.commit()
    await db.refresh(comment)

    return ForumCommentResponse(
        id=comment.id,
        post_id=comment.post_id,
        parent_comment_id=comment.parent_comment_id,
        author=AuthorPublicBadge(
            profile_id=profile.id,
            pseudonym_handle=profile.pseudonym_handle,
            avatar_seed=profile.avatar_seed,
            verified_professional_specialty=prof.specialty if prof else None,
        ),
        body=comment.body,
        visibility_status=comment.visibility_status,
        created_at=comment.created_at,
    )


async def _verify_report_target_exists(
    db: AsyncSession,
    *,
    target_type: str,
    target_id: uuid.UUID,
) -> None:
    model_map = {
        "post": ForumPost,
        "comment": ForumComment,
        "educational": EducationalContent,
        "message": Message,
        "circle": Circle,
    }
    model = model_map.get(target_type)
    if model is None:
        raise AppError("Unsupported report target type.", code="invalid_target_type")
    found = (await db.execute(select(model.id).where(model.id == target_id))).scalar_one_or_none()
    if found is None:
        raise NotFoundError("Reported content not found.")


async def submit_report(
    db: AsyncSession,
    *,
    actor: ActorContext,
    payload: ContentReportCreate,
) -> ContentReportResponse:
    await _verify_report_target_exists(
        db,
        target_type=payload.target_type,
        target_id=payload.target_id,
    )
    report = ContentReport(
        reporter_user_id=actor.subject_id,
        target_type=payload.target_type,
        target_id=payload.target_id,
        reason=payload.reason,
        details=payload.details,
    )
    db.add(report)

    existing_case = (
        await db.execute(
            select(ModerationCase).where(
                ModerationCase.target_type == payload.target_type,
                ModerationCase.target_id == payload.target_id,
                ModerationCase.status.in_(["open", "in_review"]),
            )
        )
    ).scalar_one_or_none()
    high_reasons = ("doxxing_pii", "self_harm_crisis", "harassment")
    priority = "high" if payload.reason in high_reasons else "normal"
    if existing_case is None:
        db.add(
            ModerationCase(
                target_type=payload.target_type,
                target_id=payload.target_id,
                status="open",
                priority=priority,
            )
        )
    elif priority == "high":
        existing_case.priority = "high"

    await record_audit_event(
        db,
        actor_type="user",
        actor_id=actor.subject_id,
        actor_role=actor.primary_role,
        action="community.content_reported",
        resource_type=payload.target_type,
        resource_id=payload.target_id,
        metadata_safe={"reason": payload.reason},
    )
    await db.commit()
    await db.refresh(report)
    return ContentReportResponse(
        id=report.id,
        target_type=report.target_type,
        target_id=report.target_id,
        reason=report.reason,
        details=report.details,
        created_at=report.created_at,
    )


async def list_moderation_cases(
    db: AsyncSession,
    *,
    status_filter: str | None = None,
    priority_filter: str | None = None,
) -> list[ModerationCaseResponse]:
    stmt = select(ModerationCase).order_by(desc(ModerationCase.priority), ModerationCase.created_at)
    if status_filter:
        stmt = stmt.where(ModerationCase.status == status_filter)
    if priority_filter:
        stmt = stmt.where(ModerationCase.priority == priority_filter)
    cases = (await db.execute(stmt)).scalars().all()
    if not cases:
        return []

    target_ids = [c.target_id for c in cases]
    reports = (
        await db.execute(
            select(ContentReport).where(ContentReport.target_id.in_(target_ids))
        )
    ).scalars().all()
    flags = (
        await db.execute(
            select(ModerationFlag).where(ModerationFlag.target_id.in_(target_ids))
        )
    ).scalars().all()

    rep_map: dict[tuple[str, uuid.UUID], list[ContentReportResponse]] = {}
    for rep in reports:
        rep_map.setdefault((rep.target_type, rep.target_id), []).append(
            ContentReportResponse(
                id=rep.id,
                target_type=rep.target_type,
                target_id=rep.target_id,
                reason=rep.reason,
                details=rep.details,
                created_at=rep.created_at,
            )
        )

    flag_map: dict[tuple[str, uuid.UUID], list[ModerationFlagView]] = {}
    for fl in flags:
        flag_map.setdefault((fl.target_type, fl.target_id), []).append(
            ModerationFlagView(
                id=fl.id,
                source=fl.source,
                is_advisory=fl.is_advisory,
                risk_level=fl.risk_level,
                reason=fl.reason,
                created_at=fl.created_at,
            )
        )

    return [
        ModerationCaseResponse(
            id=c.id,
            target_type=c.target_type,
            target_id=c.target_id,
            status=c.status,
            priority=c.priority,
            resolution=c.resolution,
            resolution_notes=c.resolution_notes,
            resolved_at=c.resolved_at,
            created_at=c.created_at,
            reports=rep_map.get((c.target_type, c.target_id), []),
            advisory_flags=flag_map.get((c.target_type, c.target_id), []),
        )
        for c in cases
    ]


async def _find_target_author_user_id(
    db: AsyncSession,
    *,
    target_type: str,
    target_id: uuid.UUID,
) -> uuid.UUID | None:
    if target_type == "post":
        row = (
            await db.execute(
                select(PublicProfile.user_id)
                .join(ForumPost, ForumPost.author_profile_id == PublicProfile.id)
                .where(ForumPost.id == target_id)
            )
        ).scalar_one_or_none()
        return row
    if target_type == "comment":
        row = (
            await db.execute(
                select(PublicProfile.user_id)
                .join(ForumComment, ForumComment.author_profile_id == PublicProfile.id)
                .where(ForumComment.id == target_id)
            )
        ).scalar_one_or_none()
        return row
    if target_type == "educational":
        row = (
            await db.execute(
                select(ProfessionalProfile.user_id)
                .join(
                    EducationalContent,
                    EducationalContent.author_professional_id == ProfessionalProfile.id,
                )
                .where(EducationalContent.id == target_id)
            )
        ).scalar_one_or_none()
        return row
    if target_type == "message":
        row = (
            await db.execute(select(Message.sender_user_id).where(Message.id == target_id))
        ).scalar_one_or_none()
        return row
    return None


async def resolve_moderation_case(
    db: AsyncSession,
    *,
    case_id: uuid.UUID,
    moderator: ActorContext,
    payload: ModerationResolveRequest,
) -> ModerationCaseResponse:
    """Resolve case and apply deterministic 3-strike progressive moderation when warranted."""
    case = (
        await db.execute(select(ModerationCase).where(ModerationCase.id == case_id))
    ).scalar_one_or_none()
    if case is None:
        raise NotFoundError("Moderation case not found.")

    now = datetime.now(UTC)
    case.status = "resolved"
    case.assigned_moderator_id = moderator.subject_id
    case.resolution = payload.resolution
    case.resolution_notes = payload.resolution_notes
    case.resolved_at = now

    if payload.resolution in ("hidden", "removed"):
        if case.target_type == "post":
            post = (
                await db.execute(select(ForumPost).where(ForumPost.id == case.target_id))
            ).scalar_one_or_none()
            if post is not None:
                post.visibility_status = payload.resolution
        elif case.target_type == "comment":
            comment = (
                await db.execute(select(ForumComment).where(ForumComment.id == case.target_id))
            ).scalar_one_or_none()
            if comment is not None:
                comment.visibility_status = payload.resolution
        elif case.target_type == "educational":
            edu = (
                await db.execute(
                    select(EducationalContent).where(EducationalContent.id == case.target_id)
                )
            ).scalar_one_or_none()
            if edu is not None:
                edu.status = "unpublished"

    strike_outcome: str | None = None
    if payload.apply_strike and payload.resolution != "dismissed":
        author_uid = await _find_target_author_user_id(
            db,
            target_type=case.target_type,
            target_id=case.target_id,
        )
        if author_uid is not None:
            author = (
                await db.execute(select(UserAccount).where(UserAccount.id == author_uid))
            ).scalar_one_or_none()
            if author is not None:
                author.strike_count += 1
                if author.strike_count == 1:
                    author.moderation_status = "warned"
                    strike_outcome = "warned"
                elif author.strike_count == 2:
                    author.moderation_status = "suspended"
                    author.suspended_until = now + timedelta(days=7)
                    strike_outcome = "suspended"
                else:
                    author.moderation_status = "banned"
                    author.is_active = False
                    strike_outcome = "banned"
                    await db.execute(
                        update(RefreshToken)
                        .where(
                            RefreshToken.user_id == author.id,
                            RefreshToken.revoked_at.is_(None),
                        )
                        .values(revoked_at=now)
                    )

    await record_audit_event(
        db,
        actor_type="user",
        actor_id=moderator.subject_id,
        actor_role=moderator.primary_role,
        action="moderation.case_resolved",
        resource_type="moderation_case",
        resource_id=case.id,
        metadata_safe={
            "resolution": payload.resolution,
            "apply_strike": payload.apply_strike,
            "strike_outcome": strike_outcome,
        },
    )
    await db.commit()
    cases = await list_moderation_cases(db)
    for item in cases:
        if item.id == case.id:
            return item
    raise NotFoundError("Moderation case not found after resolution.")


async def toggle_post_like(
    db: AsyncSession,
    *,
    post_id: uuid.UUID,
    actor: ActorContext,
) -> ForumPostLikeResponse:
    """Toggle like/support reaction on a visible forum post for active Circle members."""
    post = (
        await db.execute(
            select(ForumPost).where(
                ForumPost.id == post_id,
                ForumPost.visibility_status == "visible",
            )
        )
    ).scalar_one_or_none()
    if post is None:
        raise NotFoundError("Post not found.")

    mem = (
        await db.execute(
            select(CircleMembership).where(
                CircleMembership.circle_id == post.circle_id,
                CircleMembership.user_id == actor.subject_id,
                CircleMembership.status == "active",
            )
        )
    ).scalar_one_or_none()
    if mem is None:
        raise ForbiddenError("Join this Circle before reacting to posts.")

    existing = (
        await db.execute(
            select(ForumPostLike).where(
                ForumPostLike.post_id == post_id,
                ForumPostLike.user_id == actor.subject_id,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        await db.delete(existing)
        liked = False
    else:
        db.add(ForumPostLike(post_id=post_id, user_id=actor.subject_id))
        liked = True
    await db.commit()

    count = int(
        (
            await db.execute(
                select(func.count(ForumPostLike.id)).where(ForumPostLike.post_id == post_id)
            )
        ).scalar_one()
        or 0
    )
    return ForumPostLikeResponse(post_id=post_id, liked=liked, like_count=count)


async def toggle_post_save(
    db: AsyncSession,
    *,
    post_id: uuid.UUID,
    actor: ActorContext,
) -> ForumPostSaveResponse:
    """Toggle saved bookmark on a readable forum post for a signed-in user."""
    post = (
        await db.execute(
            select(ForumPost).where(
                ForumPost.id == post_id,
                ForumPost.visibility_status == "visible",
            )
        )
    ).scalar_one_or_none()
    if post is None:
        raise NotFoundError("Post not found.")

    await _ensure_circle_readable(db, circle_id=post.circle_id, actor=actor)

    existing = (
        await db.execute(
            select(ForumPostSave).where(
                ForumPostSave.post_id == post_id,
                ForumPostSave.user_id == actor.subject_id,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        await db.delete(existing)
        saved = False
    else:
        db.add(ForumPostSave(post_id=post_id, user_id=actor.subject_id))
        saved = True
    await db.commit()
    return ForumPostSaveResponse(post_id=post_id, saved=saved)


async def delete_own_post(
    db: AsyncSession,
    *,
    post_id: uuid.UUID,
    actor: ActorContext,
) -> None:
    """Allow the author of a forum post to remove their own post."""
    post = (
        await db.execute(
            select(ForumPost).where(
                ForumPost.id == post_id,
                ForumPost.visibility_status == "visible",
            )
        )
    ).scalar_one_or_none()
    if post is None:
        raise NotFoundError("Post not found.")
    profile = (
        await db.execute(select(PublicProfile).where(PublicProfile.user_id == actor.subject_id))
    ).scalar_one()
    if post.author_profile_id != profile.id:
        raise ForbiddenError("You can only delete your own posts.")
    post.visibility_status = "removed"
    await db.commit()


async def delete_own_comment(
    db: AsyncSession,
    *,
    post_id: uuid.UUID,
    comment_id: uuid.UUID,
    actor: ActorContext,
) -> None:
    """Allow the author of a reply to remove their own reply."""
    comment = (
        await db.execute(
            select(ForumComment).where(
                ForumComment.id == comment_id,
                ForumComment.post_id == post_id,
                ForumComment.visibility_status == "visible",
            )
        )
    ).scalar_one_or_none()
    if comment is None:
        raise NotFoundError("Comment not found.")
    profile = (
        await db.execute(select(PublicProfile).where(PublicProfile.user_id == actor.subject_id))
    ).scalar_one()
    if comment.author_profile_id != profile.id:
        raise ForbiddenError("You can only delete your own replies.")
    comment.visibility_status = "removed"
    await db.commit()
