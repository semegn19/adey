"""Professional Educational Content service with editorial approval gate (F-17)."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.dependencies import ActorContext
from app.core.exceptions import ForbiddenError, NotFoundError
from app.core.i18n import resolve_i18n
from app.modules.auth.models import PublicProfile
from app.modules.educational.models import EducationalContent
from app.modules.educational.schemas import (
    EducationalContentResponse,
    EducationalCreateRequest,
    EducationalReviewRequest,
    EducationalUpdateRequest,
)
from app.modules.verification.models import Organization, ProfessionalProfile


async def _hydrate_many(
    db: AsyncSession,
    rows: list[EducationalContent],
    *,
    lang: str,
) -> list[EducationalContentResponse]:
    if not rows:
        return []
    prof_ids = {r.author_professional_id for r in rows}
    org_ids = {r.organization_id for r in rows if r.organization_id is not None}

    profs = {
        p.id: p
        for p in (
            await db.execute(
                select(ProfessionalProfile).where(ProfessionalProfile.id.in_(prof_ids))
            )
        )
        .scalars()
        .all()
    }
    user_ids = {p.user_id for p in profs.values()}
    profiles_by_uid = {
        pp.user_id: pp
        for pp in (
            await db.execute(select(PublicProfile).where(PublicProfile.user_id.in_(user_ids)))
        )
        .scalars()
        .all()
    }
    orgs_by_id: dict[uuid.UUID, Organization] = {}
    if org_ids:
        orgs_by_id = {
            o.id: o
            for o in (
                await db.execute(select(Organization).where(Organization.id.in_(org_ids)))
            )
            .scalars()
            .all()
        }

    results: list[EducationalContentResponse] = []
    for r in rows:
        prof = profs[r.author_professional_id]
        pub = profiles_by_uid[prof.user_id]
        org = orgs_by_id.get(r.organization_id) if r.organization_id else None
        results.append(
            EducationalContentResponse(
                id=r.id,
                author_professional_id=r.author_professional_id,
                author_pseudonym=pub.pseudonym_handle,
                author_specialty=prof.specialty,
                organization_id=r.organization_id,
                organization_name=org.name if org else None,
                media_type=r.media_type,
                title=resolve_i18n(
                    r.title_i18n,
                    requested_lang=lang,
                    review_status=r.translation_review_status,
                ),
                summary=resolve_i18n(
                    r.summary_i18n,
                    requested_lang=lang,
                    review_status=r.translation_review_status,
                ),
                body=resolve_i18n(
                    r.body_i18n,
                    requested_lang=lang,
                    review_status=r.translation_review_status,
                ),
                media_url=r.media_url,
                tags=list(r.tags),
                status=r.status,
                published_at=r.published_at,
                updated_at=r.updated_at,
            )
        )
    return results


async def list_published_educational(
    db: AsyncSession,
    *,
    lang: str,
    tag: str | None = None,
    media_type: str | None = None,
    q: str | None = None,
    limit: int = 25,
    offset: int = 0,
) -> list[EducationalContentResponse]:
    stmt = (
        select(EducationalContent)
        .where(EducationalContent.status == "published")
        .order_by(desc(EducationalContent.published_at), desc(EducationalContent.created_at))
    )
    if tag:
        stmt = stmt.where(EducationalContent.tags.contains([tag]))
    if media_type:
        stmt = stmt.where(EducationalContent.media_type == media_type.strip())
    if q and q.strip():
        needle = q.strip().lower()
        rows = (await db.execute(stmt)).scalars().all()
        hydrated = await _hydrate_many(db, list(rows), lang=lang)
        matched = [
            item
            for item in hydrated
            if needle in item.title.text.lower()
            or needle in item.summary.text.lower()
            or needle in item.body.text.lower()
            or needle in item.author_pseudonym.lower()
            or any(needle in t.lower() for t in item.tags)
        ]
        return matched[offset : offset + limit]
    rows = (await db.execute(stmt.offset(offset).limit(limit))).scalars().all()
    return await _hydrate_many(db, list(rows), lang=lang)


async def get_published_educational(
    db: AsyncSession,
    *,
    content_id: uuid.UUID,
    lang: str,
) -> EducationalContentResponse:
    row = (
        await db.execute(
            select(EducationalContent).where(
                EducationalContent.id == content_id,
                EducationalContent.status == "published",
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise NotFoundError("Published educational content not found.")
    return (await _hydrate_many(db, [row], lang=lang))[0]


async def create_educational_content(
    db: AsyncSession,
    *,
    actor: ActorContext,
    payload: EducationalCreateRequest,
) -> EducationalContentResponse:
    prof = (
        await db.execute(
            select(ProfessionalProfile).where(
                ProfessionalProfile.user_id == actor.subject_id,
                ProfessionalProfile.verification_status == "approved",
            )
        )
    ).scalar_one_or_none()
    if prof is None:
        raise ForbiddenError("Only human-verified professionals may submit educational content.")

    row = EducationalContent(
        author_professional_id=prof.id,
        organization_id=prof.organization_id,
        media_type=payload.media_type,
        title_i18n=payload.title_i18n,
        summary_i18n=payload.summary_i18n,
        body_i18n=payload.body_i18n,
        translation_review_status=payload.translation_review_status,
        media_url=payload.media_url,
        tags=payload.tags,
        status="pending_review",
    )
    db.add(row)
    await db.flush()

    await record_audit_event(
        db,
        actor_type="user",
        actor_id=actor.subject_id,
        actor_role=actor.primary_role,
        action="educational.submitted",
        resource_type="educational_content",
        resource_id=row.id,
        metadata_safe={"media_type": row.media_type},
    )
    await db.commit()
    await db.refresh(row)
    return (await _hydrate_many(db, [row], lang="en"))[0]


async def update_educational_content(
    db: AsyncSession,
    *,
    content_id: uuid.UUID,
    actor: ActorContext,
    payload: EducationalUpdateRequest,
) -> EducationalContentResponse:
    row = (
        await db.execute(select(EducationalContent).where(EducationalContent.id == content_id))
    ).scalar_one_or_none()
    if row is None:
        raise NotFoundError("Educational content not found.")

    prof = (
        await db.execute(
            select(ProfessionalProfile).where(ProfessionalProfile.user_id == actor.subject_id)
        )
    ).scalar_one_or_none()
    is_author = prof is not None and prof.id == row.author_professional_id
    is_privileged = bool(actor.roles & {"moderator", "human_verifier", "admin"})
    if not is_author and not is_privileged:
        raise ForbiddenError("You do not have permission to modify this educational content.")

    if payload.title_i18n is not None:
        row.title_i18n = payload.title_i18n
    if payload.summary_i18n is not None:
        row.summary_i18n = payload.summary_i18n
    if payload.body_i18n is not None:
        row.body_i18n = payload.body_i18n
    if payload.translation_review_status is not None:
        row.translation_review_status = payload.translation_review_status
    if payload.media_url is not None:
        row.media_url = payload.media_url
    if payload.tags is not None:
        row.tags = payload.tags

    if payload.unpublish:
        row.status = "unpublished"
    elif not is_privileged:
        row.status = "pending_review"

    await db.commit()
    await db.refresh(row)
    return (await _hydrate_many(db, [row], lang="en"))[0]


async def list_my_educational_content(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    lang: str = "en",
) -> list[EducationalContentResponse]:
    prof = (
        await db.execute(
            select(ProfessionalProfile).where(ProfessionalProfile.user_id == user_id)
        )
    ).scalar_one_or_none()
    if prof is None:
        return []
    rows = (
        await db.execute(
            select(EducationalContent)
            .where(EducationalContent.author_professional_id == prof.id)
            .order_by(desc(EducationalContent.created_at))
        )
    ).scalars().all()
    return await _hydrate_many(db, list(rows), lang=lang)


async def list_educational_review_queue(
    db: AsyncSession,
    *,
    status_filter: str | None = None,
) -> list[EducationalContentResponse]:
    stmt = select(EducationalContent).order_by(EducationalContent.created_at)
    if status_filter:
        stmt = stmt.where(EducationalContent.status == status_filter)
    rows = (await db.execute(stmt)).scalars().all()
    return await _hydrate_many(db, list(rows), lang="en")


async def review_educational_content(
    db: AsyncSession,
    *,
    content_id: uuid.UUID,
    reviewer: ActorContext,
    payload: EducationalReviewRequest,
) -> EducationalContentResponse:
    row = (
        await db.execute(select(EducationalContent).where(EducationalContent.id == content_id))
    ).scalar_one_or_none()
    if row is None:
        raise NotFoundError("Educational content not found.")

    now = datetime.now(UTC)
    if payload.decision == "approved":
        row.status = "published"
        row.published_at = now
    elif payload.decision == "needs_correction":
        row.status = "needs_correction"
    else:
        row.status = "unpublished"

    await record_audit_event(
        db,
        actor_type="user",
        actor_id=reviewer.subject_id,
        actor_role=reviewer.primary_role,
        action=f"educational.{payload.decision}",
        resource_type="educational_content",
        resource_id=row.id,
        metadata_safe={"status": row.status},
    )
    await db.commit()
    await db.refresh(row)
    return (await _hydrate_many(db, [row], lang="en"))[0]
