"""Live Location Sharing service with explicit consent, expiry, and stop controls (F-12)."""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.exceptions import AppError, ForbiddenError, NotFoundError
from app.modules.auth.models import PublicProfile
from app.modules.location.models import LocationShareSession
from app.modules.location.schemas import LocationShareCreateRequest, LocationShareResponse
from app.modules.messaging.ws_manager import ws_manager
from app.modules.trusted_contacts.models import TrustedContact

_STALE_AFTER_SECONDS = 120


def _to_response(
    row: LocationShareSession,
    *,
    now: datetime | None = None,
) -> LocationShareResponse:
    ts = now or datetime.now(UTC)
    is_stale = True
    if row.last_ping_at is not None:
        is_stale = (ts - row.last_ping_at).total_seconds() > _STALE_AFTER_SECONDS
    return LocationShareResponse(
        id=row.id,
        owner_user_id=row.owner_user_id,
        purpose=row.purpose,
        recipient_user_ids=list(row.recipient_user_ids),
        recipient_contact_ids=list(row.recipient_contact_ids),
        status=row.status,
        expires_at=row.expires_at,
        last_lat=row.last_lat,
        last_lng=row.last_lng,
        last_ping_at=row.last_ping_at,
        is_stale=is_stale,
        stopped_at=row.stopped_at,
        created_at=row.created_at,
    )


async def start_location_share(
    db: AsyncSession,
    *,
    owner_user_id: uuid.UUID,
    payload: LocationShareCreateRequest,
) -> LocationShareResponse:
    recipient_user_ids: set[uuid.UUID] = set()
    valid_contact_ids: list[uuid.UUID] = []

    if payload.recipient_profile_ids:
        pubs = (
            await db.execute(
                select(PublicProfile).where(PublicProfile.id.in_(payload.recipient_profile_ids))
            )
        ).scalars().all()
        if len(pubs) != len(set(payload.recipient_profile_ids)):
            raise NotFoundError("One or more recipient profiles were not found.")
        for pub in pubs:
            if pub.user_id != owner_user_id:
                recipient_user_ids.add(pub.user_id)

    if payload.recipient_contact_ids:
        contacts = (
            await db.execute(
                select(TrustedContact).where(
                    TrustedContact.id.in_(payload.recipient_contact_ids),
                    TrustedContact.owner_user_id == owner_user_id,
                )
            )
        ).scalars().all()
        if len(contacts) != len(set(payload.recipient_contact_ids)):
            raise NotFoundError("One or more trusted contacts were not found.")
        for tc in contacts:
            if tc.status != "confirmed":
                raise AppError(
                    "Trusted contact must be confirmed before live location sharing.",
                    code="contact_not_confirmed",
                )
            valid_contact_ids.append(tc.id)
            if tc.target_user_id is not None:
                recipient_user_ids.add(tc.target_user_id)

    now = datetime.now(UTC)
    row = LocationShareSession(
        owner_user_id=owner_user_id,
        purpose=payload.purpose,
        recipient_user_ids=list(recipient_user_ids),
        recipient_contact_ids=valid_contact_ids,
        status="active",
        expires_at=now + timedelta(minutes=payload.duration_minutes),
    )
    db.add(row)
    await db.flush()

    await record_audit_event(
        db,
        actor_type="user",
        actor_id=owner_user_id,
        actor_role="user",
        action="location.share_started",
        resource_type="location_share_session",
        resource_id=row.id,
        metadata_safe={"purpose": payload.purpose, "duration_minutes": payload.duration_minutes},
    )
    await db.commit()
    await db.refresh(row)
    return _to_response(row, now=now)


async def ping_location_share(
    db: AsyncSession,
    *,
    session_id: uuid.UUID,
    owner_user_id: uuid.UUID,
    lat: float,
    lng: float,
) -> LocationShareResponse:
    row = (
        await db.execute(select(LocationShareSession).where(LocationShareSession.id == session_id))
    ).scalar_one_or_none()
    if row is None or row.owner_user_id != owner_user_id:
        raise NotFoundError("Location-sharing session not found.")

    now = datetime.now(UTC)
    if row.status == "stopped":
        raise ForbiddenError("Location-sharing session has already been stopped.")
    if now >= row.expires_at:
        row.status = "expired"
        await db.commit()
        raise AppError("Location-sharing session has expired.", code="location_share_expired")

    row.last_lat = lat
    row.last_lng = lng
    row.last_ping_at = now
    await db.commit()
    await db.refresh(row)

    resp = _to_response(row, now=now)
    for recipient_uid in row.recipient_user_ids:
        await ws_manager.send_to_user(
            recipient_uid,
            {
                "event": "location.ping",
                "session_id": str(row.id),
                "lat": lat,
                "lng": lng,
                "ping_at": now.isoformat(),
            },
        )
    return resp


async def stop_location_share(
    db: AsyncSession,
    *,
    session_id: uuid.UUID,
    owner_user_id: uuid.UUID,
) -> LocationShareResponse:
    row = (
        await db.execute(select(LocationShareSession).where(LocationShareSession.id == session_id))
    ).scalar_one_or_none()
    if row is None or row.owner_user_id != owner_user_id:
        raise NotFoundError("Location-sharing session not found.")

    now = datetime.now(UTC)
    row.status = "stopped"
    row.stopped_at = now
    await record_audit_event(
        db,
        actor_type="user",
        actor_id=owner_user_id,
        actor_role="user",
        action="location.share_stopped",
        resource_type="location_share_session",
        resource_id=row.id,
    )
    await db.commit()
    await db.refresh(row)
    return _to_response(row, now=now)


async def get_location_share(
    db: AsyncSession,
    *,
    session_id: uuid.UUID,
    viewer_user_id: uuid.UUID,
) -> LocationShareResponse:
    row = (
        await db.execute(select(LocationShareSession).where(LocationShareSession.id == session_id))
    ).scalar_one_or_none()
    if row is None:
        raise NotFoundError("Location-sharing session not found.")

    is_owner = row.owner_user_id == viewer_user_id
    is_recipient = viewer_user_id in row.recipient_user_ids
    if not is_owner and not is_recipient:
        raise ForbiddenError("You are not authorized to view this live location session.")

    now = datetime.now(UTC)
    if row.status == "active" and now >= row.expires_at:
        row.status = "expired"
        await db.commit()
        await db.refresh(row)

    if not is_owner and row.status != "active":
        raise ForbiddenError("This live location session is no longer active.")

    return _to_response(row, now=now)


async def list_active_location_shares(
    db: AsyncSession,
    *,
    owner_user_id: uuid.UUID,
) -> list[LocationShareResponse]:
    rows = (
        await db.execute(
            select(LocationShareSession)
            .where(
                LocationShareSession.owner_user_id == owner_user_id,
                LocationShareSession.status == "active",
            )
            .order_by(desc(LocationShareSession.created_at))
        )
    ).scalars().all()
    now = datetime.now(UTC)
    active: list[LocationShareResponse] = []
    changed = False
    for row in rows:
        if now >= row.expires_at:
            row.status = "expired"
            changed = True
        else:
            active.append(_to_response(row, now=now))
    if changed:
        await db.commit()
    return active


async def list_incoming_location_shares(
    db: AsyncSession,
    *,
    viewer_user_id: uuid.UUID,
) -> list[LocationShareResponse]:
    """List active location shares shared with this viewer by trusted contacts/buddies."""
    rows = (
        await db.execute(
            select(LocationShareSession)
            .where(
                LocationShareSession.status == "active",
                LocationShareSession.recipient_user_ids.contains([viewer_user_id]),
            )
            .order_by(desc(LocationShareSession.created_at))
        )
    ).scalars().all()
    now = datetime.now(UTC)
    active_rows: list[LocationShareSession] = []
    changed = False
    for row in rows:
        if now >= row.expires_at:
            row.status = "expired"
            changed = True
        else:
            active_rows.append(row)
    if changed:
        await db.commit()
    if not active_rows:
        return []

    owners = {
        p.user_id: p.pseudonym_handle
        for p in (
            await db.execute(
                select(PublicProfile).where(
                    PublicProfile.user_id.in_({r.owner_user_id for r in active_rows})
                )
            )
        )
        .scalars()
        .all()
    }
    responses: list[LocationShareResponse] = []
    for row in active_rows:
        item = _to_response(row, now=now)
        item.owner_pseudonym = owners.get(row.owner_user_id)
        responses.append(item)
    return responses


async def stop_all_user_location_shares(
    db: AsyncSession,
    *,
    owner_user_id: uuid.UUID,
) -> int:
    """Stop every active location-sharing session owned by the user (Quick Exit support)."""
    rows = (
        await db.execute(
            select(LocationShareSession).where(
                LocationShareSession.owner_user_id == owner_user_id,
                LocationShareSession.status == "active",
            )
        )
    ).scalars().all()
    if not rows:
        return 0
    now = datetime.now(UTC)
    for row in rows:
        row.status = "stopped"
        row.stopped_at = now
    await record_audit_event(
        db,
        actor_type="user",
        actor_id=owner_user_id,
        actor_role="user",
        action="location.share_stopped_all",
        resource_type="location_share_session",
        metadata_safe={"count": len(rows)},
    )
    await db.commit()
    return len(rows)
