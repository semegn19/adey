"""Walking Buddy matching, mutual opt-in, check-ins, and safety escalation (F-01)."""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.notifications import NotificationAdapter
from app.core.audit import record_audit_event
from app.core.exceptions import AppError, ConflictError, ForbiddenError, NotFoundError
from app.modules.auth.models import PublicProfile
from app.modules.community.schemas import AuthorPublicBadge
from app.modules.directory.service import haversine_km
from app.modules.location.models import LocationShareSession
from app.modules.messaging.models import UserBlock
from app.modules.safety.schemas import SafetyEventResponse
from app.modules.safety.service import trigger_safety_event
from app.modules.walking_buddy.models import WalkingBuddyMatch, WalkingBuddyRequest
from app.modules.walking_buddy.schemas import (
    WalkingBuddyMatchResponse,
    WalkingBuddyRequestCreate,
    WalkingBuddyRequestResponse,
)

WALKING_BUDDY_SAFETY_DISCLAIMER = (
    "Fayda-verified status confirms demo eligibility only and never proves that any "
    "participant is safe or trustworthy (FR-011, FR-072). Meet in well-lit public areas "
    "and keep a trusted contact informed."
)


async def _get_blocked_user_ids(db: AsyncSession, user_id: uuid.UUID) -> set[uuid.UUID]:
    rows = (
        await db.execute(
            select(UserBlock).where(
                or_(UserBlock.blocker_user_id == user_id, UserBlock.blocked_user_id == user_id)
            )
        )
    ).scalars().all()
    blocked: set[uuid.UUID] = set()
    for r in rows:
        blocked.add(r.blocked_user_id if r.blocker_user_id == user_id else r.blocker_user_id)
    return blocked


async def _badge_for_profile(db: AsyncSession, profile_id: uuid.UUID) -> AuthorPublicBadge:
    pub = (
        await db.execute(select(PublicProfile).where(PublicProfile.id == profile_id))
    ).scalar_one()
    return AuthorPublicBadge(
        profile_id=pub.id,
        pseudonym_handle=pub.pseudonym_handle,
        avatar_seed=pub.avatar_seed,
    )


async def _badge_for_user(db: AsyncSession, user_id: uuid.UUID) -> AuthorPublicBadge:
    pub = (
        await db.execute(select(PublicProfile).where(PublicProfile.user_id == user_id))
    ).scalar_one()
    return AuthorPublicBadge(
        profile_id=pub.id,
        pseudonym_handle=pub.pseudonym_handle,
        avatar_seed=pub.avatar_seed,
    )


def _req_to_response(
    row: WalkingBuddyRequest,
    badge: AuthorPublicBadge,
) -> WalkingBuddyRequestResponse:
    return WalkingBuddyRequestResponse(
        id=row.id,
        author=badge,
        origin_area=row.origin_area,
        destination_area=row.destination_area,
        departure_window_start=row.departure_window_start,
        departure_window_end=row.departure_window_end,
        details=row.details,
        status=row.status,
        safety_disclaimer=WALKING_BUDDY_SAFETY_DISCLAIMER,
        created_at=row.created_at,
    )


async def create_buddy_request(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    payload: WalkingBuddyRequestCreate,
) -> WalkingBuddyRequestResponse:
    pub = (
        await db.execute(select(PublicProfile).where(PublicProfile.user_id == user_id))
    ).scalar_one()
    row = WalkingBuddyRequest(
        user_id=user_id,
        public_profile_id=pub.id,
        origin_area=payload.origin_area.strip(),
        destination_area=payload.destination_area.strip(),
        origin_lat=payload.origin_lat,
        origin_lng=payload.origin_lng,
        dest_lat=payload.dest_lat,
        dest_lng=payload.dest_lng,
        departure_window_start=payload.departure_window_start,
        departure_window_end=payload.departure_window_end,
        details=payload.details.strip() if payload.details and payload.details.strip() else None,
        status="open",
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    badge = AuthorPublicBadge(
        profile_id=pub.id,
        pseudonym_handle=pub.pseudonym_handle,
        avatar_seed=pub.avatar_seed,
    )
    return _req_to_response(row, badge)


async def find_candidates(
    db: AsyncSession,
    *,
    request_id: uuid.UUID,
    user_id: uuid.UUID,
) -> list[WalkingBuddyRequestResponse]:
    my_req = (
        await db.execute(
            select(WalkingBuddyRequest).where(
                WalkingBuddyRequest.id == request_id,
                WalkingBuddyRequest.user_id == user_id,
            )
        )
    ).scalar_one_or_none()
    if my_req is None:
        raise NotFoundError("Walking buddy request not found.")

    blocked = await _get_blocked_user_ids(db, user_id)
    open_others = (
        await db.execute(
            select(WalkingBuddyRequest).where(
                WalkingBuddyRequest.status == "open",
                WalkingBuddyRequest.user_id != user_id,
                WalkingBuddyRequest.departure_window_start <= my_req.departure_window_end,
                WalkingBuddyRequest.departure_window_end >= my_req.departure_window_start,
            )
        )
    ).scalars().all()

    results: list[WalkingBuddyRequestResponse] = []
    for cand in open_others:
        if cand.user_id in blocked:
            continue
        # Match by overlapping area names or nearby origin/destination coordinates (<= 5 km)
        area_match = (
            cand.origin_area.lower() == my_req.origin_area.lower()
            and cand.destination_area.lower() == my_req.destination_area.lower()
        )
        coord_match = False
        if (
            my_req.origin_lat is not None
            and my_req.origin_lng is not None
            and cand.origin_lat is not None
            and cand.origin_lng is not None
        ):
            coord_match = (
                haversine_km(my_req.origin_lat, my_req.origin_lng, cand.origin_lat, cand.origin_lng)
                <= 5.0
            )
        if not area_match and not coord_match:
            continue
        badge = await _badge_for_profile(db, cand.public_profile_id)
        masked = AuthorPublicBadge(
            profile_id=badge.profile_id,
            pseudonym_handle="Verified walker",
            avatar_seed=badge.avatar_seed,
        )
        results.append(_req_to_response(cand, masked))
    return results


async def _match_to_response(
    db: AsyncSession,
    match: WalkingBuddyMatch,
    *,
    viewer_user_id: uuid.UUID,
) -> WalkingBuddyMatchResponse:
    is_a = match.user_a_id == viewer_user_id
    partner_uid = match.user_b_id if is_a else match.user_a_id
    partner_badge = await _badge_for_user(db, partner_uid)
    if match.status != "active":
        partner_badge = AuthorPublicBadge(
            profile_id=partner_badge.profile_id,
            pseudonym_handle="Verified walker",
            avatar_seed=partner_badge.avatar_seed,
        )
    req_a = (
        await db.execute(
            select(WalkingBuddyRequest).where(WalkingBuddyRequest.id == match.request_a_id)
        )
    ).scalar_one()
    return WalkingBuddyMatchResponse(
        id=match.id,
        request_a_id=match.request_a_id,
        request_b_id=match.request_b_id,
        partner=partner_badge,
        is_initiator=is_a,
        my_consented=match.consent_a if is_a else match.consent_b,
        partner_consented=match.consent_b if is_a else match.consent_a,
        consent_a=match.consent_a,
        consent_b=match.consent_b,
        origin_area=req_a.origin_area,
        destination_area=req_a.destination_area,
        departure_window_start=req_a.departure_window_start,
        departure_window_end=req_a.departure_window_end,
        details=req_a.details,
        my_location_session_id=(
            match.location_session_a_id if is_a else match.location_session_b_id
        ),
        partner_location_session_id=(
            match.location_session_b_id if is_a else match.location_session_a_id
        ),
        next_check_in_at=match.next_check_in_at,
        status=match.status,
        safety_disclaimer=WALKING_BUDDY_SAFETY_DISCLAIMER,
        created_at=match.created_at,
    )


async def propose_match(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    my_request_id: uuid.UUID,
    candidate_request_id: uuid.UUID,
) -> WalkingBuddyMatchResponse:
    req_a = (
        await db.execute(
            select(WalkingBuddyRequest).where(
                WalkingBuddyRequest.id == my_request_id,
                WalkingBuddyRequest.user_id == user_id,
                WalkingBuddyRequest.status == "open",
            )
        )
    ).scalar_one_or_none()
    if req_a is None:
        raise NotFoundError("Your open walking buddy request was not found.")

    req_b = (
        await db.execute(
            select(WalkingBuddyRequest).where(
                WalkingBuddyRequest.id == candidate_request_id,
                WalkingBuddyRequest.status == "open",
            )
        )
    ).scalar_one_or_none()
    if req_b is None:
        raise NotFoundError("Candidate walking buddy request is no longer open.")
    if req_b.user_id == user_id:
        raise AppError("Cannot match with your own request.", code="invalid_match")

    if req_b.user_id in await _get_blocked_user_ids(db, user_id):
        raise ForbiddenError("Cannot match with a blocked account.")

    existing = (
        await db.execute(
            select(WalkingBuddyMatch).where(
                or_(
                    and_(
                        WalkingBuddyMatch.request_a_id == req_a.id,
                        WalkingBuddyMatch.request_b_id == req_b.id,
                    ),
                    and_(
                        WalkingBuddyMatch.request_a_id == req_b.id,
                        WalkingBuddyMatch.request_b_id == req_a.id,
                    ),
                ),
                WalkingBuddyMatch.status.in_(["proposed", "active"]),
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise ConflictError("A match already exists between these requests.")

    match = WalkingBuddyMatch(
        request_a_id=req_a.id,
        request_b_id=req_b.id,
        user_a_id=req_a.user_id,
        user_b_id=req_b.user_id,
        consent_a=True,
        consent_b=False,
        status="proposed",
    )
    db.add(match)
    await db.commit()
    await db.refresh(match)
    return await _match_to_response(db, match, viewer_user_id=user_id)


async def _get_participant_match(
    db: AsyncSession,
    *,
    match_id: uuid.UUID,
    user_id: uuid.UUID,
) -> WalkingBuddyMatch:
    match = (
        await db.execute(select(WalkingBuddyMatch).where(WalkingBuddyMatch.id == match_id))
    ).scalar_one_or_none()
    if match is None:
        raise NotFoundError("Walking buddy match not found.")
    if user_id not in (match.user_a_id, match.user_b_id):
        raise ForbiddenError("You are not a participant in this walking buddy match.")
    return match


async def consent_to_match(
    db: AsyncSession,
    *,
    match_id: uuid.UUID,
    user_id: uuid.UUID,
) -> WalkingBuddyMatchResponse:
    match = await _get_participant_match(db, match_id=match_id, user_id=user_id)
    if match.status in ("cancelled", "completed", "escalated"):
        raise AppError("This match is already closed.", code="match_closed")

    if user_id == match.user_a_id:
        match.consent_a = True
    else:
        match.consent_b = True

    if match.consent_a and match.consent_b:
        match.status = "active"
        match.next_check_in_at = datetime.now(UTC) + timedelta(minutes=15)
        for req_id in (match.request_a_id, match.request_b_id):
            req = (
                await db.execute(
                    select(WalkingBuddyRequest).where(WalkingBuddyRequest.id == req_id)
                )
            ).scalar_one()
            req.status = "active"

    await db.commit()
    await db.refresh(match)
    return await _match_to_response(db, match, viewer_user_id=user_id)


async def attach_optional_location(
    db: AsyncSession,
    *,
    match_id: uuid.UUID,
    user_id: uuid.UUID,
    location_session_id: uuid.UUID,
) -> WalkingBuddyMatchResponse:
    """Optionally attach a consent-gated LocationShareSession to an active match."""
    match = await _get_participant_match(db, match_id=match_id, user_id=user_id)
    if match.status != "active":
        raise ForbiddenError("Both participants must consent before attaching live location.")

    partner_uid = match.user_b_id if user_id == match.user_a_id else match.user_a_id
    loc = (
        await db.execute(
            select(LocationShareSession).where(
                LocationShareSession.id == location_session_id,
                LocationShareSession.owner_user_id == user_id,
                LocationShareSession.status == "active",
            )
        )
    ).scalar_one_or_none()
    if loc is None:
        raise NotFoundError("Active location-sharing session owned by you was not found.")
    if partner_uid not in loc.recipient_user_ids:
        raise AppError(
            "Your location-sharing session must explicitly include your walking buddy.",
            code="partner_not_recipient",
        )

    if user_id == match.user_a_id:
        match.location_session_a_id = loc.id
    else:
        match.location_session_b_id = loc.id

    await db.commit()
    await db.refresh(match)
    return await _match_to_response(db, match, viewer_user_id=user_id)


async def record_check_in(
    db: AsyncSession,
    *,
    match_id: uuid.UUID,
    user_id: uuid.UUID,
) -> WalkingBuddyMatchResponse:
    match = await _get_participant_match(db, match_id=match_id, user_id=user_id)
    if match.status != "active":
        raise AppError("Check-ins apply only to active matches.", code="match_not_active")
    now = datetime.now(UTC)
    if user_id == match.user_a_id:
        match.last_check_in_a_at = now
    else:
        match.last_check_in_b_at = now
    match.next_check_in_at = now + timedelta(minutes=15)
    await db.commit()
    await db.refresh(match)
    return await _match_to_response(db, match, viewer_user_id=user_id)


async def cancel_match(
    db: AsyncSession,
    *,
    match_id: uuid.UUID,
    user_id: uuid.UUID,
) -> WalkingBuddyMatchResponse:
    match = await _get_participant_match(db, match_id=match_id, user_id=user_id)
    match.status = "cancelled"
    await record_audit_event(
        db,
        actor_type="user",
        actor_id=user_id,
        actor_role="user",
        action="walking_buddy.match_cancelled",
        resource_type="walking_buddy_match",
        resource_id=match.id,
    )
    await db.commit()
    await db.refresh(match)
    return await _match_to_response(db, match, viewer_user_id=user_id)


async def escalate_match_to_sos(
    db: AsyncSession,
    *,
    match_id: uuid.UUID,
    user_id: uuid.UUID,
    notifier: NotificationAdapter,
) -> SafetyEventResponse:
    """Escalate an active walking buddy walk directly into an SOS safety event."""
    match = await _get_participant_match(db, match_id=match_id, user_id=user_id)
    match.status = "escalated"
    loc_id = (
        match.location_session_a_id if user_id == match.user_a_id else match.location_session_b_id
    )
    await db.flush()
    return await trigger_safety_event(
        db,
        user_id=user_id,
        event_type="sos",
        trigger_method="button",
        location_session_id=loc_id,
        note="Escalated from Walking Buddy session.",
        notifier=notifier,
    )


async def list_my_buddy_requests(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
) -> list[WalkingBuddyRequestResponse]:
    """List recent Walking Buddy route requests created by the caller."""
    rows = (
        await db.execute(
            select(WalkingBuddyRequest)
            .where(WalkingBuddyRequest.user_id == user_id)
            .order_by(WalkingBuddyRequest.created_at.desc())
            .limit(20)
        )
    ).scalars().all()
    if not rows:
        return []
    badge = await _badge_for_user(db, user_id)
    return [_req_to_response(r, badge) for r in rows]


async def list_my_buddy_matches(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
) -> list[WalkingBuddyMatchResponse]:
    """List Walking Buddy matches involving the caller."""
    rows = (
        await db.execute(
            select(WalkingBuddyMatch)
            .where(
                or_(
                    WalkingBuddyMatch.user_a_id == user_id,
                    WalkingBuddyMatch.user_b_id == user_id,
                )
            )
            .order_by(WalkingBuddyMatch.created_at.desc())
            .limit(20)
        )
    ).scalars().all()
    return [await _match_to_response(db, m, viewer_user_id=user_id) for m in rows]
