"""Resource Library service with human-review publication gate (FR-030 to FR-033)."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.dependencies import ActorContext
from app.core.exceptions import ForbiddenError, NotFoundError
from app.core.i18n import resolve_i18n
from app.modules.resources.models import Resource, ResourceBookmark, ResourceReview
from app.modules.resources.schemas import (
    ResourceBookmarkResponse,
    ResourceCreateRequest,
    ResourceResponse,
    ResourceReviewRequest,
    ResourceUpdateRequest,
)

_SAFETY_SENSITIVE_CATEGORIES = frozenset({"emergency_contact", "legal", "health"})


def _to_response(row: Resource, *, lang: str) -> ResourceResponse:
    sensitive = row.category in _SAFETY_SENSITIVE_CATEGORIES
    return ResourceResponse(
        id=row.id,
        external_ref=row.external_ref,
        category=row.category,
        title=resolve_i18n(
            row.title_i18n,
            requested_lang=lang,
            review_status=row.translation_review_status,
            safety_sensitive=sensitive,
        ),
        summary=resolve_i18n(
            row.summary_i18n,
            requested_lang=lang,
            review_status=row.translation_review_status,
            safety_sensitive=sensitive,
        ),
        body=resolve_i18n(
            row.body_i18n,
            requested_lang=lang,
            review_status=row.translation_review_status,
            safety_sensitive=sensitive,
        ),
        contacts=list(row.contacts),
        external_links=list(row.external_links),
        tags=list(row.tags),
        source_provenance=row.source_provenance,
        source_type=row.source_type,
        status=row.status,
        last_verified_at=row.last_verified_at,
        updated_at=row.updated_at,
    )


async def list_published_resources(
    db: AsyncSession,
    *,
    lang: str,
    category: str | None = None,
    tag: str | None = None,
    q: str | None = None,
    limit: int = 25,
    offset: int = 0,
) -> list[ResourceResponse]:
    """Return ONLY human-approved published resources (FR-032)."""
    stmt = (
        select(Resource)
        .where(Resource.status == "published")
        .order_by(desc(Resource.last_verified_at), desc(Resource.created_at))
    )
    if category:
        stmt = stmt.where(Resource.category == category)
    if tag and tag.strip():
        stmt = stmt.where(Resource.tags.contains([tag.strip()]))

    rows = (await db.execute(stmt)).scalars().all()
    items = [_to_response(r, lang=lang) for r in rows]

    if q and q.strip():
        needle = q.strip().lower()
        items = [
            item
            for item in items
            if needle in item.title.text.lower()
            or needle in item.summary.text.lower()
            or needle in item.body.text.lower()
        ]

    return items[offset : offset + limit]


async def list_my_resources(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    lang: str,
) -> list[ResourceResponse]:
    """Return resources submitted by the current user across all review statuses."""
    rows = (
        await db.execute(
            select(Resource)
            .where(Resource.created_by_user_id == user_id)
            .order_by(desc(Resource.created_at))
        )
    ).scalars().all()
    return [_to_response(r, lang=lang) for r in rows]


async def get_published_resource(
    db: AsyncSession,
    *,
    resource_id: uuid.UUID,
    lang: str,
) -> ResourceResponse:
    row = (
        await db.execute(
            select(Resource).where(
                Resource.id == resource_id,
                Resource.status == "published",
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise NotFoundError("Published resource not found.")
    return _to_response(row, lang=lang)


async def submit_resource(
    db: AsyncSession,
    *,
    actor: ActorContext,
    payload: ResourceCreateRequest,
) -> ResourceResponse:
    """Create a resource in pending_review so human approval precedes publication (FR-032)."""
    row = Resource(
        category=payload.category,
        title_i18n=payload.title_i18n,
        summary_i18n=payload.summary_i18n,
        body_i18n=payload.body_i18n,
        translation_review_status=payload.translation_review_status,
        contacts=payload.contacts,
        external_links=payload.external_links,
        tags=payload.tags,
        source_provenance=payload.source_provenance,
        source_type=payload.source_type,
        status="pending_review",
        created_by_user_id=actor.subject_id,
    )
    db.add(row)
    await db.flush()

    await record_audit_event(
        db,
        actor_type="user",
        actor_id=actor.subject_id,
        actor_role=actor.primary_role,
        action="resources.submitted",
        resource_type="resource",
        resource_id=row.id,
        metadata_safe={"category": row.category, "source_type": row.source_type},
    )
    await db.commit()
    await db.refresh(row)
    return _to_response(row, lang="en")


async def update_resource(
    db: AsyncSession,
    *,
    resource_id: uuid.UUID,
    actor: ActorContext,
    payload: ResourceUpdateRequest,
) -> ResourceResponse:
    """Correct or update a resource; non-verifier edits return it to pending_review (FR-033)."""
    row = (
        await db.execute(select(Resource).where(Resource.id == resource_id))
    ).scalar_one_or_none()
    if row is None:
        raise NotFoundError("Resource not found.")

    is_privileged = bool(actor.roles & {"human_verifier", "admin"})
    if not is_privileged and row.created_by_user_id != actor.subject_id:
        raise ForbiddenError("You do not have permission to edit this resource.")

    if payload.category is not None:
        row.category = payload.category
    if payload.title_i18n is not None:
        row.title_i18n = payload.title_i18n
    if payload.summary_i18n is not None:
        row.summary_i18n = payload.summary_i18n
    if payload.body_i18n is not None:
        row.body_i18n = payload.body_i18n
    if payload.translation_review_status is not None:
        row.translation_review_status = payload.translation_review_status
    if payload.contacts is not None:
        row.contacts = payload.contacts
    if payload.source_provenance is not None:
        row.source_provenance = payload.source_provenance

    if not is_privileged:
        row.status = "pending_review"
    else:
        row.last_verified_at = datetime.now(UTC)

    await record_audit_event(
        db,
        actor_type="user",
        actor_id=actor.subject_id,
        actor_role=actor.primary_role,
        action="resources.updated",
        resource_type="resource",
        resource_id=row.id,
        metadata_safe={"status": row.status},
    )
    await db.commit()
    await db.refresh(row)
    return _to_response(row, lang="en")


async def list_verifier_resources(
    db: AsyncSession,
    *,
    status_filter: str | None = None,
) -> list[ResourceResponse]:
    stmt = select(Resource).order_by(Resource.created_at)
    if status_filter:
        stmt = stmt.where(Resource.status == status_filter)
    rows = (await db.execute(stmt)).scalars().all()
    return [_to_response(r, lang="en") for r in rows]


async def review_resource(
    db: AsyncSession,
    *,
    resource_id: uuid.UUID,
    reviewer: ActorContext,
    payload: ResourceReviewRequest,
) -> ResourceResponse:
    """Approve, request correction, or withdraw a resource (FR-032, FR-033)."""
    row = (
        await db.execute(select(Resource).where(Resource.id == resource_id))
    ).scalar_one_or_none()
    if row is None:
        raise NotFoundError("Resource not found.")

    now = datetime.now(UTC)
    if payload.decision == "approved":
        row.status = "published"
        row.last_verified_at = now
    elif payload.decision == "needs_correction":
        row.status = "needs_correction"
    else:
        row.status = "withdrawn"

    review = ResourceReview(
        resource_id=row.id,
        reviewer_user_id=reviewer.subject_id,
        decision=payload.decision,
        notes=payload.notes,
        reviewed_at=now,
    )
    db.add(review)

    await record_audit_event(
        db,
        actor_type="user",
        actor_id=reviewer.subject_id,
        actor_role=reviewer.primary_role,
        action=f"resources.{payload.decision}",
        resource_type="resource",
        resource_id=row.id,
        metadata_safe={"status": row.status},
    )
    await db.commit()
    await db.refresh(row)
    return _to_response(row, lang="en")


async def list_bookmarked_resources(
    db: AsyncSession,
    *,
    actor: ActorContext,
    lang: str,
) -> list[ResourceResponse]:
    """Return published resources bookmarked by the current actor."""
    rows = (
        await db.execute(
            select(Resource)
            .join(ResourceBookmark, ResourceBookmark.resource_id == Resource.id)
            .where(
                ResourceBookmark.subject_type == actor.subject_type,
                ResourceBookmark.subject_id == actor.subject_id,
                Resource.status == "published",
            )
            .order_by(desc(ResourceBookmark.created_at))
        )
    ).scalars().all()
    return [_to_response(r, lang=lang) for r in rows]


async def toggle_resource_bookmark(
    db: AsyncSession,
    *,
    actor: ActorContext,
    resource_id: uuid.UUID,
) -> ResourceBookmarkResponse:
    """Toggle bookmark state for a published resource belonging to this actor."""
    resource = (
        await db.execute(
            select(Resource).where(
                Resource.id == resource_id,
                Resource.status == "published",
            )
        )
    ).scalar_one_or_none()
    if resource is None:
        raise NotFoundError("Published resource not found.")

    existing = (
        await db.execute(
            select(ResourceBookmark).where(
                ResourceBookmark.subject_type == actor.subject_type,
                ResourceBookmark.subject_id == actor.subject_id,
                ResourceBookmark.resource_id == resource_id,
            )
        )
    ).scalar_one_or_none()

    if existing is not None:
        await db.delete(existing)
        await db.commit()
        return ResourceBookmarkResponse(resource_id=resource_id, bookmarked=False)

    db.add(
        ResourceBookmark(
            subject_type=actor.subject_type,
            subject_id=actor.subject_id,
            resource_id=resource_id,
        )
    )
    await db.commit()
    return ResourceBookmarkResponse(resource_id=resource_id, bookmarked=True)
