"""FR-104 Nearby-User SOS Notification service.

Implements all five mandatory SRS prerequisites before enabling nearby alerts:
1. Recipient eligibility (restricted eligibility + active moderation status + opt-in presence).
2. Unbundled explicit consent (`nearby_sos_broadcast` and `nearby_sos_responder`).
3. Location minimization (~300m grid rounding, distance bands, masked responder refs).
4. Abuse prevention (bidirectional UserBlock, broadcast cooldown, responder abuse report).
5. Honest response expectations (voluntary community alert only; never police/dispatched).
"""

import math
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, desc, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.config import get_settings
from app.core.exceptions import AppError, ConsentRequiredError, ForbiddenError, NotFoundError
from app.core.security import FieldEncryptor
from app.modules.auth.models import PublicProfile, UserAccount
from app.modules.community.models import ContentReport
from app.modules.consent.service import has_active_consent
from app.modules.location.models import LocationShareSession
from app.modules.messaging.models import UserBlock
from app.modules.messaging.ws_manager import ws_manager
from app.modules.safety.models import AlertDelivery, NearbyResponderPresence, SafetyEvent
from app.modules.safety.schemas import (
    NearbyAlertReportRequest,
    NearbyAlertRespondRequest,
    NearbyAlertResponse,
    NearbyLiveDistanceResponse,
    NearbyLiveDistanceUpdateRequest,
    NearbyPresenceResponse,
    NearbyPresenceUpdateRequest,
)
from app.modules.trusted_contacts.service import count_confirmed_trusted_contacts

NEARBY_ELIGIBILITY_NOTICE_I18N: dict[str, str] = {
    "en": "Identity/Fayda verification is not proof of a participant's safety (FR-072).",
    "am": "የማንነት/ፋይዳ ማረጋገጫ የአንድ ተሳታፊ ደህንነት ማረጋገጫ አይደለም (FR-072)።",
    "om": "Mirkaneessuun eenyummaa/Fayda wabii nageenya hirmaataa miti (FR-072).",
    "ti": "መረጋገጺ መንነት/ፋይዳ ናይ ተሳታፊ ድሕነት መረጋገጺ ኣይኮነን (FR-072)።",
    "so": "Xaqiijinta aqoonsiga/Fayda ma aha caddeyn badbaadada ka qaybgalaha (FR-072).",
}
NEARBY_EXPECTATION_NOTICE_I18N: dict[str, str] = {
    "en": (
        "Voluntary community SOS alert only—recipients are not police, medical, or emergency "
        "dispatchers and have no obligation to intervene physically (FR-104, FR-106). "
        "Prioritize your safety or contact 7711."
    ),
    "am": (
        "የበጎ ፈቃድ የማኅበረሰብ SOS ማንቂያ ብቻ ነው—ተቀባዮች ፖሊስ፣ የሕክምና ወይም የአደጋ ጊዜ መላኪያዎች አይደሉም "
        "እና በአካል ጣልቃ የመግባት ግዴታ የለባቸውም (FR-104, FR-106)። "
        "ደህንነትዎን ያስቀድሙ ወይም 7711 ይደውሉ።"
    ),
    "om": (
        "Akeekkachiisa SOS hawaasaa fedhii irratti hundaa'e qofa—fudhataan poolisii, ogeessa yaalaa "
        "ykn ergaa balaa tasaa miti; qaamaan gidduu seenuufis dirqama hin qaban (FR-104, FR-106). "
        "Nageenya keetiif dursa kenni ykn 7711 bilbili."
    ),
    "ti": (
        "ናይ ወለንታ ማሕበረሰባዊ መጠንቀቕታ SOS ጥራይ እዩ—ተቐበልቲ ፖሊስ፣ ሕክምና ወይ ህጹጽ ኣካል ኣይኮኑን፤ "
        "ብኣካል ጣልቃ ናይ ምእታው ግዴታ እውን የብሎምን (FR-104, FR-106)። "
        "ንድሕነትኩም ቀዳምነት ሃቡ ወይ ናብ 7711 ደውሉ።"
    ),
    "so": (
        "Waa digniin SOS bulsho oo ikhtiyaari ah oo keliya—kuwa helaa ma aha booliis, dhakhaatiir, "
        "ama shaqaale gurmad degdeg ah mana laha waajibaad inay jir ahaan u soo farageliyaan (FR-104, FR-106). "
        "Mudnaanta sii badbaadadaada ama la xiriir 7711."
    ),
}
NEARBY_PLATFORM_LIMITATION_I18N: dict[str, str] = {
    "en": (
        "Location accuracy and browser notifications depend on device connectivity; do not rely "
        "solely on nearby alerts (FR-093, NFR-011)."
    ),
    "am": (
        "የአካባቢ ትክክለኛነት እና የብራውዘር ማሳወቂያዎች በመሣሪያው የኔትወርክ ግንኙነት ላይ የተመሰረቱ ናቸው፤ "
        "በአቅራቢያ ማንቂያዎች ላይ ብቻ አይመኩ (FR-093, NFR-011)።"
    ),
    "om": (
        "Sirrummaan bakkaa fi beeksisni biraawuzarii qunnamtii meeshaa irratti hundaa'a; "
        "akeekkachiisa naannoo qofa irratti hin hirkatin (FR-093, NFR-011)."
    ),
    "ti": (
        "ትኽክለኛነት ቦታን መፍለጢታት ብራውዘርን ኣብ ምትእስሳር መሳርሒ ይምርኮሱ፤ "
        "ኣብ ናይ ቀረባ መጠንቀቕታታት ጥራይ ኣይትመርኮሱ (FR-093, NFR-011)።"
    ),
    "so": (
        "Saxnaanta goobta iyo ogeysiisyada biraawsarku waxay ku xiran yihiin xiriirka qalabka; "
        "ha ku tiirsanaan digniinaha dhow oo keliya (FR-093, NFR-011)."
    ),
}
_CAMOUFLAGED_NOTICE_I18N: dict[str, str] = {
    "en": "Your period might come today. Don't forget your pads!",
    "am": "የወር አበባዎ ዛሬ ሊመጣ ይችላል። ፓድዎን አይርሱ!",
    "om": "Laguun kee har'a dhufuu danda'a. Paadii kee hin dagatin!",
    "ti": "ጽግያትኪ ሎሚ ክመጽእ ይኽእል እዩ። ፓድኪ ኣይትረስዒ!",
    "so": "Caadadaada ayaa maanta imaan karta. Ha illoobin suufkaaga!",
}

NEARBY_ELIGIBILITY_NOTICE = NEARBY_ELIGIBILITY_NOTICE_I18N["en"]
NEARBY_EXPECTATION_NOTICE = NEARBY_EXPECTATION_NOTICE_I18N["en"]
NEARBY_PLATFORM_LIMITATION = NEARBY_PLATFORM_LIMITATION_I18N["en"]


def quantize_coord(val: float, grid_deg: float = 0.003) -> float:
    """Snap coordinate to a ~300m coarse grid to prevent exact GPS exposure."""
    return round(round(val / grid_deg) * grid_deg, 6)


def haversine_meters(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Great-circle distance in meters between two WGS84 points."""
    r = 6_371_000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(min(1.0, math.sqrt(a)))


def quantize_distance_meters(meters: float) -> int:
    """Round distance to 25m steps (floor 25m) to avoid sub-25m trilateration leaks."""
    return max(25, round(meters / 25.0) * 25)


def format_distance_band(meters: float) -> str:
    """Map distance in meters to a privacy-preserving distance band."""
    if meters <= 250:
        return "within_250m"
    if meters <= 500:
        return "within_500m"
    if meters <= 1000:
        return "500m_to_1km"
    if meters <= 2000:
        return "1km_to_2km"
    return "2km_to_3km"


async def update_responder_presence(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    payload: NearbyPresenceUpdateRequest,
    lang: str = "en",
) -> NearbyPresenceResponse:
    """Enable, refresh, or clear opted-in coarse nearby responder presence."""
    now = datetime.now(UTC)
    eligibility = NEARBY_ELIGIBILITY_NOTICE_I18N.get(lang, NEARBY_ELIGIBILITY_NOTICE)
    expectation = NEARBY_EXPECTATION_NOTICE_I18N.get(lang, NEARBY_EXPECTATION_NOTICE)
    if not payload.is_available:
        await db.execute(
            delete(NearbyResponderPresence).where(NearbyResponderPresence.user_id == user_id)
        )
        await record_audit_event(
            db,
            actor_type="user",
            actor_id=user_id,
            actor_role="user",
            action="safety.nearby_presence_disabled",
            resource_type="nearby_responder_presence",
        )
        await db.commit()
        return NearbyPresenceResponse(
            is_available=False,
            eligibility_notice=eligibility,
            safety_expectation_notice=expectation,
        )

    if payload.lat is None or payload.lng is None:
        raise AppError(
            "Latitude and longitude are required when enabling nearby responder presence.",
            code="location_required",
        )

    settings = get_settings()
    ttl_min = min(payload.duration_minutes, settings.NEARBY_PRESENCE_MAX_TTL_MINUTES)
    expires_at = now + timedelta(minutes=ttl_min)
    lat_c = quantize_coord(payload.lat)
    lng_c = quantize_coord(payload.lng)

    stmt = (
        pg_insert(NearbyResponderPresence)
        .values(
            user_id=user_id,
            lat_coarse=lat_c,
            lng_coarse=lng_c,
            radius_meters=payload.radius_meters,
            is_available=True,
            expires_at=expires_at,
            updated_at=now,
        )
        .on_conflict_do_update(
            index_elements=[NearbyResponderPresence.user_id],
            set_={
                "lat_coarse": lat_c,
                "lng_coarse": lng_c,
                "radius_meters": payload.radius_meters,
                "is_available": True,
                "expires_at": expires_at,
                "updated_at": now,
            },
        )
    )
    await db.execute(stmt)
    await record_audit_event(
        db,
        actor_type="user",
        actor_id=user_id,
        actor_role="user",
        action="safety.nearby_presence_enabled",
        resource_type="nearby_responder_presence",
        metadata_safe={"radius_meters": payload.radius_meters, "ttl_minutes": ttl_min},
    )
    await db.commit()
    return NearbyPresenceResponse(
        is_available=True,
        lat_coarse=lat_c,
        lng_coarse=lng_c,
        radius_meters=payload.radius_meters,
        expires_at=expires_at,
        eligibility_notice=eligibility,
        safety_expectation_notice=expectation,
    )


async def get_responder_presence(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    lang: str = "en",
) -> NearbyPresenceResponse:
    """Return active coarse presence or is_available=False if expired/unset."""
    now = datetime.now(UTC)
    eligibility = NEARBY_ELIGIBILITY_NOTICE_I18N.get(lang, NEARBY_ELIGIBILITY_NOTICE)
    expectation = NEARBY_EXPECTATION_NOTICE_I18N.get(lang, NEARBY_EXPECTATION_NOTICE)
    row = (
        await db.execute(
            select(NearbyResponderPresence).where(NearbyResponderPresence.user_id == user_id)
        )
    ).scalar_one_or_none()
    if row is None or not row.is_available or row.expires_at <= now:
        return NearbyPresenceResponse(
            is_available=False,
            eligibility_notice=eligibility,
            safety_expectation_notice=expectation,
        )
    return NearbyPresenceResponse(
        is_available=True,
        lat_coarse=row.lat_coarse,
        lng_coarse=row.lng_coarse,
        radius_meters=row.radius_meters,
        expires_at=row.expires_at,
        eligibility_notice=eligibility,
        safety_expectation_notice=expectation,
    )


async def _resolve_sender_coords(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    location_session_id: uuid.UUID | None,
    lat: float | None,
    lng: float | None,
) -> tuple[float, float] | None:
    if lat is not None and lng is not None:
        return lat, lng
    if location_session_id is not None:
        loc = (
            await db.execute(
                select(LocationShareSession).where(
                    LocationShareSession.id == location_session_id,
                    LocationShareSession.owner_user_id == user_id,
                    LocationShareSession.status == "active",
                )
            )
        ).scalar_one_or_none()
        if loc is not None and loc.last_lat is not None and loc.last_lng is not None:
            return loc.last_lat, loc.last_lng
    return None


async def _is_responder_eligible(
    db: AsyncSession,
    *,
    account: UserAccount,
    now: datetime,
) -> bool:
    if not account.is_active or account.moderation_status in ("suspended", "banned"):
        return False
    if account.suspended_until is not None and account.suspended_until > now:
        return False
    if account.safety_pledge_accepted_at is None:
        return False
    roles = set(account.roles)
    if not (account.is_fayda_verified_dummy or roles & {"verified_professional", "verified_ngo"}):
        return False
    if not await has_active_consent(
        db,
        subject_type="user",
        subject_id=account.id,
        purpose="nearby_sos_responder",
    ):
        return False
    return (await count_confirmed_trusted_contacts(db, account.id)) >= 1


async def dispatch_nearby_sos_broadcast(
    db: AsyncSession,
    *,
    event: SafetyEvent,
    user_id: uuid.UUID,
    notify_nearby_users: bool | None,
    nearby_radius_meters: int | None,
    lat: float | None,
    lng: float | None,
) -> bool:
    """Broadcast coarse FR-104 SOS notifications to eligible, consented nearby responders."""
    if event.event_type == "duress":
        if notify_nearby_users is True:
            raise AppError(
                "Nearby-user broadcasts are forbidden for covert duress signals.",
                code="duress_nearby_forbidden",
            )
        return False

    has_consent = await has_active_consent(
        db,
        subject_type="user",
        subject_id=user_id,
        purpose="nearby_sos_broadcast",
    )
    if notify_nearby_users is True and not has_consent:
        raise ConsentRequiredError(
            "Explicit consent for 'nearby_sos_broadcast' is required to alert nearby users.",
            details={"purpose": "nearby_sos_broadcast"},
        )
    if notify_nearby_users is False or not has_consent:
        return False

    sender_acc = (
        await db.execute(select(UserAccount).where(UserAccount.id == user_id))
    ).scalar_one()
    now = datetime.now(UTC)
    if sender_acc.moderation_status in ("suspended", "banned") or (
        sender_acc.suspended_until is not None and sender_acc.suspended_until > now
    ):
        return False

    coords = await _resolve_sender_coords(
        db,
        user_id=user_id,
        location_session_id=event.location_session_id,
        lat=lat,
        lng=lng,
    )
    if coords is None:
        if notify_nearby_users is True:
            raise AppError(
                "Coordinates or an active location session with coordinates are required for "
                "nearby SOS broadcast.",
                code="location_required",
            )
        return False

    settings = get_settings()
    cooldown_cutoff = now - timedelta(seconds=settings.NEARBY_SOS_COOLDOWN_SECONDS)
    recent_broadcast = (
        await db.execute(
            select(SafetyEvent.id)
            .where(
                SafetyEvent.user_id == user_id,
                SafetyEvent.nearby_broadcast_sent_at.is_not(None),
                SafetyEvent.nearby_broadcast_sent_at >= cooldown_cutoff,
                SafetyEvent.id != event.id,
            )
            .limit(1)
        )
    ).scalar_one_or_none()
    if recent_broadcast is not None:
        await record_audit_event(
            db,
            actor_type="user",
            actor_id=user_id,
            actor_role="user",
            action="safety.nearby_broadcast_cooldown_skipped",
            resource_type="safety_event",
            resource_id=event.id,
        )
        return False

    s_lat, s_lng = coords
    encryptor = FieldEncryptor()
    event.anchor_lat_encrypted = encryptor.encrypt_text(f"{s_lat:.6f}")
    event.anchor_lng_encrypted = encryptor.encrypt_text(f"{s_lng:.6f}")
    event.nearby_broadcast_sent_at = now

    effective_radius = nearby_radius_meters or settings.NEARBY_SOS_DEFAULT_RADIUS_METERS

    # Load bidirectional user blocks
    block_rows = (
        await db.execute(
            select(UserBlock).where(
                or_(
                    UserBlock.blocker_user_id == user_id,
                    UserBlock.blocked_user_id == user_id,
                )
            )
        )
    ).scalars().all()
    blocked_ids = {
        b.blocked_user_id if b.blocker_user_id == user_id else b.blocker_user_id
        for b in block_rows
    }

    presences = (
        await db.execute(
            select(NearbyResponderPresence, UserAccount)
            .join(UserAccount, UserAccount.id == NearbyResponderPresence.user_id)
            .where(
                NearbyResponderPresence.user_id != user_id,
                NearbyResponderPresence.is_available.is_(True),
                NearbyResponderPresence.expires_at > now,
            )
        )
    ).all()

    matched: list[tuple[float, uuid.UUID]] = []
    for presence, account in presences:
        if presence.user_id in blocked_ids:
            continue
        if not await _is_responder_eligible(db, account=account, now=now):
            continue
        dist_m = haversine_meters(s_lat, s_lng, presence.lat_coarse, presence.lng_coarse)
        if dist_m <= min(effective_radius, presence.radius_meters):
            matched.append((dist_m, presence.user_id))

    matched.sort(key=lambda item: item[0])
    matched = matched[: settings.NEARBY_SOS_MAX_RESPONDERS]

    coarse_s_lat = quantize_coord(s_lat)
    coarse_s_lng = quantize_coord(s_lng)
    any_delivered = False
    for idx, (dist_m, responder_id) in enumerate(matched, start=1):
        band = format_distance_band(dist_m)
        q_meters = quantize_distance_meters(dist_m)
        delivery = AlertDelivery(
            safety_event_id=event.id,
            recipient_type="nearby_user",
            recipient_ref=f"Nearby responder #{idx}",
            recipient_user_id=responder_id,
            channel="in_app",
            is_simulated=False,
            delivery_status="delivered",
            status_detail=f"Discreet coarse nearby alert sent ({band}).",
            distance_band=band,
            coarse_lat=coarse_s_lat,
            coarse_lng=coarse_s_lng,
            live_distance_agreed=False,
            last_distance_meters=q_meters,
        )
        db.add(delivery)
        any_delivered = True
        await ws_manager.send_to_user(
            responder_id,
            {
                "event": "safety.nearby_sos_received",
                "safety_event_id": str(event.id),
                "distance_band": band,
                "coarse_lat": coarse_s_lat,
                "coarse_lng": coarse_s_lng,
                "discreet_preview": "Your period might come today. Don't forget your pads!",
            },
        )

    return any_delivered


async def _to_nearby_alert_response(
    db: AsyncSession,
    *,
    delivery: AlertDelivery,
    event: SafetyEvent,
    lang: str = "en",
) -> NearbyAlertResponse:
    sender_handle: str | None = None
    if delivery.delivery_status == "acknowledged" and delivery.response_action != "declined":
        sender_handle = (
            await db.execute(
                select(PublicProfile.pseudonym_handle).where(PublicProfile.user_id == event.user_id)
            )
        ).scalar_one_or_none()

    return NearbyAlertResponse(
        delivery_id=delivery.id,
        safety_event_id=event.id,
        event_status=event.status,
        delivery_status=delivery.delivery_status,
        response_action=delivery.response_action,
        live_distance_agreed=delivery.live_distance_agreed,
        current_distance_meters=(
            delivery.last_distance_meters if delivery.live_distance_agreed else None
        ),
        distance_band=delivery.distance_band or "within_1km",
        coarse_lat=delivery.coarse_lat or 0.0,
        coarse_lng=delivery.coarse_lng or 0.0,
        sender_handle=sender_handle,
        attempted_at=delivery.attempted_at,
        acknowledged_at=delivery.acknowledged_at,
        camouflaged_notice=_CAMOUFLAGED_NOTICE_I18N.get(lang, _CAMOUFLAGED_NOTICE_I18N["en"]),
        safety_expectation_notice=NEARBY_EXPECTATION_NOTICE_I18N.get(
            lang, NEARBY_EXPECTATION_NOTICE
        ),
        platform_limitation_notice=NEARBY_PLATFORM_LIMITATION_I18N.get(
            lang, NEARBY_PLATFORM_LIMITATION
        ),
    )


async def list_nearby_alerts(
    db: AsyncSession,
    *,
    responder_user_id: uuid.UUID,
    lang: str = "en",
) -> list[NearbyAlertResponse]:
    """List FR-104 nearby SOS alerts addressed to this responder (sender PII stripped)."""
    rows = (
        await db.execute(
            select(AlertDelivery, SafetyEvent)
            .join(SafetyEvent, SafetyEvent.id == AlertDelivery.safety_event_id)
            .where(
                AlertDelivery.recipient_user_id == responder_user_id,
                AlertDelivery.recipient_type == "nearby_user",
            )
            .order_by(desc(AlertDelivery.attempted_at))
        )
    ).all()
    return [await _to_nearby_alert_response(db, delivery=d, event=e, lang=lang) for d, e in rows]


async def respond_to_nearby_alert(
    db: AsyncSession,
    *,
    delivery_id: uuid.UUID,
    responder_user_id: uuid.UUID,
    payload: NearbyAlertRespondRequest,
    lang: str = "en",
) -> NearbyAlertResponse:
    """Acknowledge or decline a nearby SOS alert; reveals handle & live-distance opt-in on ack."""
    row = (
        await db.execute(
            select(AlertDelivery, SafetyEvent)
            .join(SafetyEvent, SafetyEvent.id == AlertDelivery.safety_event_id)
            .where(
                AlertDelivery.id == delivery_id,
                AlertDelivery.recipient_user_id == responder_user_id,
                AlertDelivery.recipient_type == "nearby_user",
            )
        )
    ).one_or_none()
    if row is None:
        raise NotFoundError("Nearby SOS alert not found.")
    delivery, event = row

    if event.status in ("cancelled", "false_alarm", "resolved"):
        raise AppError(
            "Cannot respond to an SOS alert that has already closed.",
            code="event_closed",
        )

    now = datetime.now(UTC)
    delivery.response_action = payload.action
    if payload.action == "declined":
        delivery.delivery_status = "declined"
        delivery.live_distance_agreed = False
        delivery.acknowledged_at = None
    else:
        delivery.delivery_status = "acknowledged"
        delivery.acknowledged_at = now
        delivery.live_distance_agreed = payload.agree_live_distance
        if event.status in ("created", "delivery_attempted", "delivered"):
            event.status = "acknowledged"
        await ws_manager.send_to_user(
            event.user_id,
            {
                "event": "safety.nearby_acknowledged",
                "safety_event_id": str(event.id),
                "responder_label": delivery.recipient_ref,
                "action": payload.action,
                "live_distance_agreed": payload.agree_live_distance,
            },
        )

    await record_audit_event(
        db,
        actor_type="user",
        actor_id=responder_user_id,
        actor_role="user",
        action=f"safety.nearby_alert_{payload.action}",
        resource_type="alert_delivery",
        resource_id=delivery.id,
        metadata_safe={"live_distance_agreed": delivery.live_distance_agreed},
    )
    await db.commit()
    await db.refresh(delivery)
    await db.refresh(event)
    return await _to_nearby_alert_response(db, delivery=delivery, event=event, lang=lang)


async def update_nearby_live_distance(
    db: AsyncSession,
    *,
    delivery_id: uuid.UUID,
    responder_user_id: uuid.UUID,
    payload: NearbyLiveDistanceUpdateRequest,
    lang: str = "en",
) -> NearbyLiveDistanceResponse:
    """Recompute live approach distance when an acknowledged responder agrees and moves."""
    row = (
        await db.execute(
            select(AlertDelivery, SafetyEvent)
            .join(SafetyEvent, SafetyEvent.id == AlertDelivery.safety_event_id)
            .where(
                AlertDelivery.id == delivery_id,
                AlertDelivery.recipient_user_id == responder_user_id,
                AlertDelivery.recipient_type == "nearby_user",
            )
        )
    ).one_or_none()
    if row is None:
        raise NotFoundError("Nearby SOS alert not found.")
    delivery, event = row

    if event.status in ("cancelled", "false_alarm", "resolved"):
        raise AppError("SOS alert has already closed; live distance stopped.", code="event_closed")
    if delivery.delivery_status != "acknowledged" or not delivery.live_distance_agreed:
        raise ForbiddenError(
            "Responder must acknowledge and agree to live distance before updating proximity."
        )
    if not await has_active_consent(
        db,
        subject_type="user",
        subject_id=event.user_id,
        purpose="nearby_sos_broadcast",
    ):
        raise ForbiddenError("Sender withdrew nearby SOS consent; live distance stopped.")

    target_coords: tuple[float, float] | None = None
    if event.location_session_id is not None:
        loc = (
            await db.execute(
                select(LocationShareSession).where(
                    LocationShareSession.id == event.location_session_id,
                    LocationShareSession.status == "active",
                )
            )
        ).scalar_one_or_none()
        if loc is not None and loc.last_lat is not None and loc.last_lng is not None:
            target_coords = (loc.last_lat, loc.last_lng)

    if target_coords is None and event.anchor_lat_encrypted and event.anchor_lng_encrypted:
        encryptor = FieldEncryptor()
        target_coords = (
            float(encryptor.decrypt_text(event.anchor_lat_encrypted)),
            float(encryptor.decrypt_text(event.anchor_lng_encrypted)),
        )

    if target_coords is None:
        raise AppError(
            "Active sender reference coordinates are no longer available.",
            code="no_coords",
        )

    raw_m = haversine_meters(payload.lat, payload.lng, target_coords[0], target_coords[1])
    new_m = quantize_distance_meters(raw_m)
    prev_m = delivery.last_distance_meters
    if prev_m is None or new_m == prev_m:
        trend = "steady"
    elif new_m < prev_m:
        trend = "closer"
    else:
        trend = "farther"

    band = format_distance_band(raw_m)
    delivery.last_distance_meters = new_m
    delivery.distance_band = band

    now = datetime.now(UTC)
    presence = (
        await db.execute(
            select(NearbyResponderPresence).where(
                NearbyResponderPresence.user_id == responder_user_id
            )
        )
    ).scalar_one_or_none()
    if presence is not None:
        presence.lat_coarse = quantize_coord(payload.lat)
        presence.lng_coarse = quantize_coord(payload.lng)
        presence.updated_at = now

    await ws_manager.send_to_user(
        event.user_id,
        {
            "event": "safety.nearby_distance_updated",
            "safety_event_id": str(event.id),
            "responder_label": delivery.recipient_ref,
            "current_distance_meters": new_m,
            "distance_band": band,
            "trend": trend,
        },
    )
    await db.commit()
    return NearbyLiveDistanceResponse(
        delivery_id=delivery.id,
        safety_event_id=event.id,
        current_distance_meters=new_m,
        distance_band=band,
        trend=trend,
        updated_at=now,
        safety_expectation_notice=NEARBY_EXPECTATION_NOTICE_I18N.get(
            lang, NEARBY_EXPECTATION_NOTICE
        ),
    )


async def report_nearby_alert_abuse(
    db: AsyncSession,
    *,
    delivery_id: uuid.UUID,
    responder_user_id: uuid.UUID,
    payload: NearbyAlertReportRequest,
) -> None:
    """Report a suspicious/abusive nearby SOS alert and optionally block future alerts."""
    row = (
        await db.execute(
            select(AlertDelivery, SafetyEvent)
            .join(SafetyEvent, SafetyEvent.id == AlertDelivery.safety_event_id)
            .where(
                AlertDelivery.id == delivery_id,
                AlertDelivery.recipient_user_id == responder_user_id,
                AlertDelivery.recipient_type == "nearby_user",
            )
        )
    ).one_or_none()
    if row is None:
        raise NotFoundError("Nearby SOS alert not found.")
    delivery, event = row

    delivery.delivery_status = "declined"
    delivery.response_action = "declined"
    delivery.live_distance_agreed = False

    report = ContentReport(
        reporter_user_id=responder_user_id,
        target_type="nearby_sos_event",
        target_id=event.id,
        reason=payload.reason.strip(),
        details=payload.details.strip() if payload.details else None,
    )
    db.add(report)

    if payload.block_sender:
        block_stmt = (
            pg_insert(UserBlock)
            .values(blocker_user_id=responder_user_id, blocked_user_id=event.user_id)
            .on_conflict_do_nothing(
                index_elements=[UserBlock.blocker_user_id, UserBlock.blocked_user_id]
            )
        )
        await db.execute(block_stmt)

    await record_audit_event(
        db,
        actor_type="user",
        actor_id=responder_user_id,
        actor_role="user",
        action="safety.nearby_alert_reported",
        resource_type="safety_event",
        resource_id=event.id,
        metadata_safe={"blocked_sender": payload.block_sender},
    )
    await db.commit()
