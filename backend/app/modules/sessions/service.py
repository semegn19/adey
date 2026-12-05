"""Group discussion sessions service with invitee-gated external URLs (FR-130 to FR-133)."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import ActorContext
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.core.i18n import resolve_i18n
from app.core.security import FieldEncryptor
from app.modules.auth.models import PublicProfile
from app.modules.sessions.models import GroupSession, GroupSessionParticipant
from app.modules.sessions.schemas import (
    GroupSessionCreateRequest,
    GroupSessionDetailResponse,
    GroupSessionSummaryResponse,
)
from app.modules.verification.models import ProfessionalProfile


async def _hydrate_sessions(
    db: AsyncSession,
    rows: list[GroupSession],
    *,
    actor: ActorContext | None,
    lang: str,
) -> list[tuple[GroupSession, GroupSessionSummaryResponse]]:
    if not rows:
        return []
    prof_ids = {r.host_professional_id for r in rows}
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
    host_uids = {p.user_id for p in profs.values()}
    host_pubs = {
        pp.user_id: pp
        for pp in (
            await db.execute(select(PublicProfile).where(PublicProfile.user_id.in_(host_uids)))
        )
        .scalars()
        .all()
    }

    my_parts: dict[uuid.UUID, GroupSessionParticipant] = {}
    if actor and actor.subject_type == "user":
        parts = (
            await db.execute(
                select(GroupSessionParticipant).where(
                    GroupSessionParticipant.user_id == actor.subject_id,
                    GroupSessionParticipant.session_id.in_([r.id for r in rows]),
                )
            )
        ).scalars().all()
        my_parts = {p.session_id: p for p in parts}

    out: list[tuple[GroupSession, GroupSessionSummaryResponse]] = []
    for r in rows:
        prof = profs[r.host_professional_id]
        pub = host_pubs[prof.user_id]
        part = my_parts.get(r.id)
        summary = GroupSessionSummaryResponse(
            id=r.id,
            host_professional_id=r.host_professional_id,
            host_pseudonym=pub.pseudonym_handle,
            organization_id=r.organization_id,
            title=resolve_i18n(r.title_i18n, requested_lang=lang),
            description=resolve_i18n(r.description_i18n, requested_lang=lang),
            scheduled_at=r.scheduled_at,
            duration_mins=r.duration_mins,
            eligibility_policy=r.eligibility_policy,
            max_participants=r.max_participants,
            status=r.status,
            my_participation_status=part.status if part else None,
        )
        out.append((r, summary))
    return out


async def list_sessions(
    db: AsyncSession,
    *,
    actor: ActorContext | None,
    lang: str,
) -> list[GroupSessionSummaryResponse]:
    rows = (
        await db.execute(
            select(GroupSession)
            .where(GroupSession.status == "scheduled")
            .order_by(GroupSession.scheduled_at)
        )
    ).scalars().all()
    hydrated = await _hydrate_sessions(db, list(rows), actor=actor, lang=lang)
    return [summary for _, summary in hydrated]


async def create_session(
    db: AsyncSession,
    *,
    host_user_id: uuid.UUID,
    payload: GroupSessionCreateRequest,
    lang: str,
) -> GroupSessionDetailResponse:
    prof = (
        await db.execute(
            select(ProfessionalProfile).where(
                ProfessionalProfile.user_id == host_user_id,
                ProfessionalProfile.verification_status == "approved",
            )
        )
    ).scalar_one_or_none()
    if prof is None:
        raise ForbiddenError("Only human-verified professionals may schedule group sessions.")

    encryptor = FieldEncryptor()
    raw_url = str(payload.meeting_url)
    row = GroupSession(
        host_professional_id=prof.id,
        organization_id=prof.organization_id,
        title_i18n=payload.title_i18n,
        description_i18n=payload.description_i18n,
        scheduled_at=payload.scheduled_at,
        duration_mins=payload.duration_mins,
        meeting_url_encrypted=encryptor.encrypt_text(raw_url),
        eligibility_policy=payload.eligibility_policy,
        max_participants=payload.max_participants,
        status="scheduled",
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)

    summary = (await _hydrate_sessions(db, [row], actor=None, lang=lang))[0][1]
    return GroupSessionDetailResponse(**summary.model_dump(), meeting_url=raw_url)


async def get_session_detail(
    db: AsyncSession,
    *,
    session_id: uuid.UUID,
    actor: ActorContext | None,
    lang: str,
) -> GroupSessionDetailResponse:
    row = (
        await db.execute(select(GroupSession).where(GroupSession.id == session_id))
    ).scalar_one_or_none()
    if row is None:
        raise NotFoundError("Group session not found.")

    summary = (await _hydrate_sessions(db, [row], actor=actor, lang=lang))[0][1]
    meeting_url: str | None = None

    if actor and actor.subject_type == "user":
        prof = (
            await db.execute(
                select(ProfessionalProfile.id).where(
                    ProfessionalProfile.user_id == actor.subject_id
                )
            )
        ).scalar_one_or_none()
        is_host = prof is not None and prof == row.host_professional_id
        is_eligible_participant = summary.my_participation_status in ("registered", "invited")
        if is_host or is_eligible_participant:
            meeting_url = FieldEncryptor().decrypt_text(row.meeting_url_encrypted)

    return GroupSessionDetailResponse(**summary.model_dump(), meeting_url=meeting_url)


async def register_for_session(
    db: AsyncSession,
    *,
    session_id: uuid.UUID,
    user_id: uuid.UUID,
) -> dict[str, str]:
    session_obj = (
        await db.execute(select(GroupSession).where(GroupSession.id == session_id))
    ).scalar_one_or_none()
    if session_obj is None:
        raise NotFoundError("Group session not found.")
    if session_obj.status != "scheduled":
        raise ForbiddenError("Registration is closed for this session.")
    if session_obj.eligibility_policy == "invite_only":
        raise ForbiddenError("This session is invite-only.")

    existing = (
        await db.execute(
            select(GroupSessionParticipant).where(
                GroupSessionParticipant.session_id == session_id,
                GroupSessionParticipant.user_id == user_id,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        if existing.status == "removed":
            raise ForbiddenError("You were removed from this session.")
        return {"session_id": str(session_id), "status": existing.status}

    active_count = int(
        (
            await db.execute(
                select(func.count(GroupSessionParticipant.id)).where(
                    GroupSessionParticipant.session_id == session_id,
                    GroupSessionParticipant.status.in_(["registered", "invited"]),
                )
            )
        ).scalar_one()
        or 0
    )
    if active_count >= session_obj.max_participants:
        raise ConflictError("This group session is already full.")

    pub = (
        await db.execute(select(PublicProfile).where(PublicProfile.user_id == user_id))
    ).scalar_one()
    part_status = (
        "registered" if session_obj.eligibility_policy == "open_registered" else "pending"
    )
    db.add(
        GroupSessionParticipant(
            session_id=session_id,
            user_id=user_id,
            public_profile_id=pub.id,
            status=part_status,
        )
    )
    await db.commit()
    return {"session_id": str(session_id), "status": part_status}


async def manage_session_participant(
    db: AsyncSession,
    *,
    session_id: uuid.UUID,
    host_user_id: uuid.UUID,
    target_profile_id: uuid.UUID,
    action: str,
) -> dict[str, str]:
    session_obj = (
        await db.execute(select(GroupSession).where(GroupSession.id == session_id))
    ).scalar_one_or_none()
    if session_obj is None:
        raise NotFoundError("Group session not found.")

    host_prof = (
        await db.execute(
            select(ProfessionalProfile).where(ProfessionalProfile.user_id == host_user_id)
        )
    ).scalar_one_or_none()
    if host_prof is None or host_prof.id != session_obj.host_professional_id:
        raise ForbiddenError("Only the session host may manage participants.")

    target_pub = (
        await db.execute(select(PublicProfile).where(PublicProfile.id == target_profile_id))
    ).scalar_one_or_none()
    if target_pub is None:
        raise NotFoundError("Target profile not found.")

    part = (
        await db.execute(
            select(GroupSessionParticipant).where(
                GroupSessionParticipant.session_id == session_id,
                GroupSessionParticipant.user_id == target_pub.user_id,
            )
        )
    ).scalar_one_or_none()

    new_status = {"invite": "invited", "approve": "registered", "remove": "removed"}[action]
    if part is None:
        part = GroupSessionParticipant(
            session_id=session_id,
            user_id=target_pub.user_id,
            public_profile_id=target_pub.id,
            status=new_status,
        )
        db.add(part)
    else:
        part.status = new_status

    await db.commit()
    return {
        "session_id": str(session_id),
        "profile_id": str(target_profile_id),
        "status": new_status,
    }
