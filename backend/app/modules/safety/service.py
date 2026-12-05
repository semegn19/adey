"""SOS & Duress safety service with duress PIN and honest delivery tracking (F-08, F-09)."""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.notifications import NotificationAdapter
from app.adapters.storage import StorageAdapter
from app.core.audit import record_audit_event
from app.core.config import get_settings
from app.core.exceptions import (
    AppError,
    ConsentRequiredError,
    ForbiddenError,
    NotFoundError,
    UnauthorizedError,
)
from app.core.security import FieldEncryptor, hash_password, verify_password
from app.core.uploads import validate_audio_upload
from app.modules.auth.models import PublicProfile, UserAccount
from app.modules.consent.service import has_active_consent
from app.modules.location.models import LocationShareSession
from app.modules.messaging.ws_manager import ws_manager
from app.modules.safety.models import AlertDelivery, SafetyEvent
from app.modules.safety.nearby_service import dispatch_nearby_sos_broadcast
from app.modules.safety.schemas import (
    AlertDeliveryResponse,
    IncomingTrustedAlertResponse,
    SafetyEventResponse,
)
from app.modules.trusted_contacts.models import TrustedContact

_HONEST_SOS_NOTICE_I18N: dict[str, str] = {
    "en": (
        "Prototype alert delivery uses simulated helpline/SMS adapters (is_simulated=true). "
        "No live police or emergency dispatch is performed (FR-106, NFR-011)."
    ),
    "am": (
        "የፕሮቶታይፕ ማንቂያ ማድረሻ የተመሰለ የስልክ መስመር/SMS አስማሚዎችን ይጠቀማል (is_simulated=true)። "
        "ቀጥተኛ የፖሊስ ወይም የአደጋ ጊዜ ኃይል አይላክም (FR-106, NFR-011)።"
    ),
    "om": (
        "Ergaan akeekkachiisaa pirootootaayippii adaptoota sarara gargaarsaa/SMS fakkeessaa fayyadama (is_simulated=true). "
        "Ergaan poolisii ykn balaa tasaa kallattii hin raawwatamu (FR-106, NFR-011)."
    ),
    "ti": (
        "ናይ ፕሮቶታይፕ መጠንቀቕታ ምብጻሕ ዝተመሰሉ ናይ መስመር ስልኪ/SMS ኣዳፕተራት ይጥቀም (is_simulated=true)። "
        "ቀጥታዊ ፖሊስ ወይ ህጹጽ ሓይሊ ኣይስደድን (FR-106, NFR-011)።"
    ),
    "so": (
        "Dirista digniinta nooca tijaabada ahi waxay adeegsataa khadadka caawinta/SMS la ekaysiiyey (is_simulated=true). "
        "Lama diro booliis ama gurmad degdeg ah oo toos ah (FR-106, NFR-011)."
    ),
}
_PLATFORM_LIMITATION_NOTICE_I18N: dict[str, str] = {
    "en": (
        "Browser audio recording or motion triggers cannot be guaranteed to continue if the tab "
        "is backgrounded, closed, or the device is locked (FR-093)."
    ),
    "am": (
        "ታቡ ወደ ጀርባ ከሄደ፣ ከተዘጋ ወይም መሣሪያው ከተቆለፈ የብራውዘር ድምፅ መቅጃ ወይም የእንቅስቃሴ ቀስቃሾች "
        "መቀጠላቸው ዋስትና የለውም (FR-093)።"
    ),
    "om": (
        "Yoo taabiin duubatti deebi'e, cufame ykn meeshaan cufame waraabbiin sagalee biraawuzarii ykn "
        "kakaastonni sochii itti fufuu isaanii mirkaneessuun hin danda'amu (FR-093)."
    ),
    "ti": (
        "ታብ ናብ ድሕሪት እንተኸይዱ፣ እንተተዓጽዩ ወይ መሳርሒ እንተተዓጽዩ ናይ ብራውዘር ድምጺ መቅረጺ ወይ "
        "ምንቅስቓስ መበገሲ ምቕጻሎም ውሕስነት የብሉን (FR-093)።"
    ),
    "so": (
        "Duubista codka ee biraawsarka ama kiciyeyaasha dhaqdhaqaaqa lama dammaanad qaadi karo inay "
        "sii shaqeeyaan haddii tab-ka gadaal loo dhigo, la xidho, ama qalabku qufulmo (FR-093)."
    ),
}
_HONEST_SOS_NOTICE = _HONEST_SOS_NOTICE_I18N["en"]
_PLATFORM_LIMITATION_NOTICE = _PLATFORM_LIMITATION_NOTICE_I18N["en"]


def _infer_ethiopia_region(lat: float, lng: float) -> str:
    """Map coarse consented coordinates to a macro-region for aggregate statistics only."""
    if 8.83 <= lat <= 9.10 and 38.64 <= lng <= 38.92:
        return "Addis Ababa"
    if 9.52 <= lat <= 9.72 and 41.76 <= lng <= 42.02:
        return "Dire Dawa"
    if 9.24 <= lat <= 9.40 and 42.04 <= lng <= 42.26:
        return "Harari"
    if 6.35 <= lat <= 7.25 and 38.15 <= lng <= 39.05:
        return "Sidama"
    if 12.20 <= lat <= 14.90 and 36.40 <= lng <= 40.00:
        return "Tigray"
    if 8.80 <= lat <= 14.50 and 39.80 <= lng <= 42.40 and lng > 40.10:
        return "Afar"
    if 9.30 <= lat <= 13.70 and 35.20 <= lng <= 40.00:
        return "Amhara"
    if 9.00 <= lat <= 11.95 and 34.10 <= lng <= 36.85 and lng < 36.35:
        return "Benishangul-Gumuz"
    if 7.00 <= lat <= 8.65 and 33.00 <= lng <= 35.40:
        return "Gambela"
    if 7.30 <= lat <= 8.50 and 37.30 <= lng <= 38.75:
        return "Central Ethiopia"
    if 5.40 <= lat <= 7.60 and 35.00 <= lng <= 37.25:
        return "South West Ethiopia"
    if 4.40 <= lat <= 6.80 and 36.00 <= lng <= 38.80:
        return "South Ethiopia"
    if 4.00 <= lat <= 10.60 and 40.50 <= lng <= 48.00 and lng > 42.25:
        return "Somali"
    if 3.40 <= lat <= 10.40 and 34.50 <= lng <= 43.00:
        return "Oromia"
    return "Other"


async def _load_deliveries(
    db: AsyncSession,
    event_ids: list[uuid.UUID],
) -> dict[uuid.UUID, list[AlertDeliveryResponse]]:
    if not event_ids:
        return {}
    rows = (
        await db.execute(
            select(AlertDelivery)
            .where(AlertDelivery.safety_event_id.in_(event_ids))
            .order_by(AlertDelivery.attempted_at)
        )
    ).scalars().all()
    grouped: dict[uuid.UUID, list[AlertDeliveryResponse]] = {}
    for r in rows:
        grouped.setdefault(r.safety_event_id, []).append(
            AlertDeliveryResponse(
                id=r.id,
                recipient_type=r.recipient_type,
                recipient_ref=r.recipient_ref,
                channel=r.channel,
                is_simulated=r.is_simulated,
                delivery_status=r.delivery_status,
                status_detail=r.status_detail,
                distance_band=r.distance_band,
                last_distance_meters=(r.last_distance_meters if r.live_distance_agreed else None),
                attempted_at=r.attempted_at,
                acknowledged_at=r.acknowledged_at,
            )
        )
    return grouped


def _to_response(
    event: SafetyEvent,
    deliveries: list[AlertDeliveryResponse],
    lang: str = "en",
) -> SafetyEventResponse:
    return SafetyEventResponse(
        id=event.id,
        event_type=event.event_type,
        trigger_method=event.trigger_method,
        status=event.status,
        location_session_id=event.location_session_id,
        has_audio=event.audio_storage_ref is not None,
        audio_filename=event.audio_filename,
        honest_status_notice=_HONEST_SOS_NOTICE_I18N.get(lang, _HONEST_SOS_NOTICE),
        platform_limitation_notice=_PLATFORM_LIMITATION_NOTICE_I18N.get(
            lang, _PLATFORM_LIMITATION_NOTICE
        ),
        created_at=event.created_at,
        cancelled_at=event.cancelled_at,
        resolved_at=event.resolved_at,
        deliveries=deliveries,
    )


async def set_duress_pin(
    db: AsyncSession,
    *,
    account: UserAccount,
    duress_pin: str,
    current_password: str,
    current_duress_pin: str | None = None,
) -> None:
    """Store hashed separate duress stop PIN after password (and prior PIN) re-auth (FR-092)."""
    if not verify_password(current_password, account.password_hash):
        raise UnauthorizedError("Current password is incorrect.", code="reauth_required")
    if account.duress_pin_hash is not None:
        if not current_duress_pin or not verify_password(
            current_duress_pin, account.duress_pin_hash
        ):
            raise UnauthorizedError(
                "Current duress PIN is required before replacing it.",
                code="invalid_duress_pin",
            )
    account.duress_pin_hash = hash_password(duress_pin)
    await record_audit_event(
        db,
        actor_type="user",
        actor_id=account.id,
        actor_role="user",
        action="safety.duress_pin_updated",
        resource_type="user_account",
        resource_id=account.id,
    )
    await db.commit()


async def _dispatch_alert_deliveries(
    db: AsyncSession,
    *,
    event: SafetyEvent,
    user_id: uuid.UUID,
    notifier: NotificationAdapter,
) -> bool:
    """Attempt deliveries to designated 24h helpline stub and consented trusted contacts."""
    any_delivered = False

    # 1. Default designated 24-hour helpline (simulated prototype per FR-102, FR-106)
    helpline_res = await notifier.send(
        recipient="designated-24h-helpline-demo",
        channel="simulated_helpline",
        message=f"Safety alert ({event.event_type})",
        discreet=False,
    )
    db.add(
        AlertDelivery(
            safety_event_id=event.id,
            recipient_type="designated_helpline",
            recipient_ref="designated-24h-helpline (demo)",
            channel="simulated_helpline",
            is_simulated=helpline_res.is_simulated,
            delivery_status="delivered" if helpline_res.delivered else "failed",
            status_detail=helpline_res.detail,
        )
    )
    if helpline_res.delivered:
        any_delivered = True

    # 2. Confirmed trusted contacts (only if trusted_contact_sharing consent is active)
    tc_consent = await has_active_consent(
        db,
        subject_type="user",
        subject_id=user_id,
        purpose="trusted_contact_sharing",
    )
    if tc_consent:
        contacts = (
            await db.execute(
                select(TrustedContact).where(
                    TrustedContact.owner_user_id == user_id,
                    TrustedContact.status == "confirmed",
                )
            )
        ).scalars().all()
        encryptor = FieldEncryptor()
        for tc in contacts:
            if tc.contact_channel == "in_app" and tc.target_user_id is not None:
                db.add(
                    AlertDelivery(
                        safety_event_id=event.id,
                        recipient_type="trusted_contact",
                        recipient_ref=tc.display_name,
                        recipient_user_id=tc.target_user_id,
                        channel="in_app",
                        is_simulated=False,
                        delivery_status="delivered",
                        status_detail="Delivered to trusted contact's in-app inbox.",
                    )
                )
                any_delivered = True
                await ws_manager.send_to_user(
                    tc.target_user_id,
                    {
                        "event": "safety.alert_received",
                        "safety_event_id": str(event.id),
                        "event_type": event.event_type,
                        "discreet_preview": "Your period might come today. Don't forget your pads!",
                    },
                )
            elif tc.contact_value_encrypted:
                phone = encryptor.decrypt_text(tc.contact_value_encrypted)
                sms_res = await notifier.send(
                    recipient=phone,
                    channel="sms",
                    message=f"Urgent check-in requested by {tc.display_name}.",
                    discreet=True,
                )
                db.add(
                    AlertDelivery(
                        safety_event_id=event.id,
                        recipient_type="trusted_contact",
                        recipient_ref=tc.display_name,
                        channel="sms",
                        is_simulated=sms_res.is_simulated,
                        delivery_status="delivered" if sms_res.delivered else "failed",
                        status_detail=sms_res.detail,
                    )
                )
                if sms_res.delivered:
                    any_delivered = True

    return any_delivered


async def trigger_safety_event(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    event_type: str,
    trigger_method: str,
    location_session_id: uuid.UUID | None,
    note: str | None,
    notifier: NotificationAdapter,
    notify_nearby_users: bool | None = None,
    nearby_radius_meters: int | None = None,
    lat: float | None = None,
    lng: float | None = None,
    region: str | None = None,
    lang: str = "en",
) -> SafetyEventResponse:
    if (lat is not None or lng is not None) and notify_nearby_users is not True:
        has_loc_consent = await has_active_consent(
            db,
            subject_type="user",
            subject_id=user_id,
            purpose="live_location_sharing",
        )
        has_nearby_consent = await has_active_consent(
            db,
            subject_type="user",
            subject_id=user_id,
            purpose="nearby_sos_broadcast",
        )
        if not has_loc_consent and not has_nearby_consent:
            lat = None
            lng = None

    resolved_region: str | None = region.strip()[:100] if region and region.strip() else None
    if resolved_region is None and lat is not None and lng is not None:
        resolved_region = _infer_ethiopia_region(lat, lng)

    if location_session_id is not None:
        loc = (
            await db.execute(
                select(LocationShareSession).where(
                    LocationShareSession.id == location_session_id,
                    LocationShareSession.owner_user_id == user_id,
                )
            )
        ).scalar_one_or_none()
        if loc is None:
            raise NotFoundError("Referenced location-sharing session not found.")

    encryptor = FieldEncryptor()
    event = SafetyEvent(
        user_id=user_id,
        event_type=event_type,
        trigger_method=trigger_method,
        status="created",
        region=resolved_region,
        location_session_id=location_session_id,
        note_encrypted=encryptor.encrypt_text(note.strip()) if note else None,
    )
    db.add(event)
    await db.flush()

    event.status = "delivery_attempted"
    delivered = await _dispatch_alert_deliveries(
        db,
        event=event,
        user_id=user_id,
        notifier=notifier,
    )
    nearby_delivered = await dispatch_nearby_sos_broadcast(
        db,
        event=event,
        user_id=user_id,
        notify_nearby_users=notify_nearby_users,
        nearby_radius_meters=nearby_radius_meters,
        lat=lat,
        lng=lng,
    )
    if delivered or nearby_delivered:
        event.status = "delivered"

    await record_audit_event(
        db,
        actor_type="user",
        actor_id=user_id,
        actor_role="user",
        action=f"safety.{event_type}_triggered",
        resource_type="safety_event",
        resource_id=event.id,
        metadata_safe={"trigger_method": trigger_method, "status": event.status},
    )
    await db.commit()
    await db.refresh(event)
    d_map = await _load_deliveries(db, [event.id])
    return _to_response(event, d_map.get(event.id, []), lang=lang)


async def list_my_safety_events(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    lang: str = "en",
) -> list[SafetyEventResponse]:
    rows = (
        await db.execute(
            select(SafetyEvent)
            .where(SafetyEvent.user_id == user_id)
            .order_by(desc(SafetyEvent.created_at))
        )
    ).scalars().all()
    d_map = await _load_deliveries(db, [r.id for r in rows])
    return [_to_response(r, d_map.get(r.id, []), lang=lang) for r in rows]


async def get_safety_event(
    db: AsyncSession,
    *,
    event_id: uuid.UUID,
    user_id: uuid.UUID,
    lang: str = "en",
) -> SafetyEventResponse:
    row = (
        await db.execute(
            select(SafetyEvent).where(SafetyEvent.id == event_id, SafetyEvent.user_id == user_id)
        )
    ).scalar_one_or_none()
    if row is None:
        raise NotFoundError("Safety event not found.")
    d_map = await _load_deliveries(db, [row.id])
    return _to_response(row, d_map.get(row.id, []), lang=lang)


async def repeat_safety_ping(
    db: AsyncSession,
    *,
    event_id: uuid.UUID,
    user_id: uuid.UUID,
    notifier: NotificationAdapter,
    lang: str = "en",
) -> SafetyEventResponse:
    event = (
        await db.execute(
            select(SafetyEvent).where(SafetyEvent.id == event_id, SafetyEvent.user_id == user_id)
        )
    ).scalar_one_or_none()
    if event is None:
        raise NotFoundError("Safety event not found.")
    if event.status in ("cancelled", "false_alarm", "resolved"):
        raise AppError(
            "Cannot repeat notifications for a closed safety event.",
            code="event_closed",
        )

    await _dispatch_alert_deliveries(db, event=event, user_id=user_id, notifier=notifier)
    await db.commit()
    d_map = await _load_deliveries(db, [event.id])
    return _to_response(event, d_map.get(event.id, []), lang=lang)


async def cancel_or_mark_false_alarm(
    db: AsyncSession,
    *,
    event_id: uuid.UUID,
    account: UserAccount,
    new_status: str,
    duress_pin: str | None,
    lang: str = "en",
) -> SafetyEventResponse:
    event = (
        await db.execute(
            select(SafetyEvent).where(
                SafetyEvent.id == event_id,
                SafetyEvent.user_id == account.id,
            )
        )
    ).scalar_one_or_none()
    if event is None:
        raise NotFoundError("Safety event not found.")

    if event.event_type == "duress" and account.duress_pin_hash is not None:
        if not duress_pin or not verify_password(duress_pin, account.duress_pin_hash):
            raise ForbiddenError(
                "Valid duress stop PIN is required to stop a duress alert.",
                code="invalid_duress_pin",
            )

    now = datetime.now(UTC)
    event.status = new_status
    event.cancelled_at = now
    event.resolved_at = now
    event.anchor_lat_encrypted = None
    event.anchor_lng_encrypted = None

    nearby_recipients = (
        await db.execute(
            select(AlertDelivery.recipient_user_id).where(
                AlertDelivery.safety_event_id == event.id,
                AlertDelivery.recipient_type == "nearby_user",
                AlertDelivery.recipient_user_id.is_not(None),
            )
        )
    ).scalars().all()
    for rid in nearby_recipients:
        if rid is not None:
            await ws_manager.send_to_user(
                rid,
                {
                    "event": "safety.nearby_alert_closed",
                    "safety_event_id": str(event.id),
                    "status": new_status,
                },
            )

    await record_audit_event(
        db,
        actor_type="user",
        actor_id=account.id,
        actor_role="user",
        action=f"safety.event_{new_status}",
        resource_type="safety_event",
        resource_id=event.id,
    )
    await db.commit()
    await db.refresh(event)
    d_map = await _load_deliveries(db, [event.id])
    return _to_response(event, d_map.get(event.id, []), lang=lang)


async def acknowledge_safety_delivery(
    db: AsyncSession,
    *,
    event_id: uuid.UUID,
    recipient_user_id: uuid.UUID,
    lang: str = "en",
) -> SafetyEventResponse:
    """Allow an in-app trusted-contact recipient to acknowledge receipt of an alert."""
    deliveries = (
        await db.execute(
            select(AlertDelivery).where(
                AlertDelivery.safety_event_id == event_id,
                AlertDelivery.recipient_user_id == recipient_user_id,
                AlertDelivery.recipient_type != "nearby_user",
            )
        )
    ).scalars().all()
    if not deliveries:
        raise ForbiddenError("You are not an in-app alert recipient for this safety event.")

    now = datetime.now(UTC)
    for delivery in deliveries:
        delivery.delivery_status = "acknowledged"
        delivery.acknowledged_at = now

    event = (
        await db.execute(select(SafetyEvent).where(SafetyEvent.id == event_id))
    ).scalar_one()
    if event.status in ("created", "delivery_attempted", "delivered"):
        event.status = "acknowledged"

    await db.commit()
    await db.refresh(event)
    d_map = await _load_deliveries(db, [event.id])
    return _to_response(event, d_map.get(event.id, []), lang=lang)


async def attach_safety_audio(
    db: AsyncSession,
    *,
    storage: StorageAdapter,
    event_id: uuid.UUID,
    user_id: uuid.UUID,
    filename: str,
    content: bytes,
    lang: str = "en",
) -> SafetyEventResponse:
    event = (
        await db.execute(
            select(SafetyEvent).where(SafetyEvent.id == event_id, SafetyEvent.user_id == user_id)
        )
    ).scalar_one_or_none()
    if event is None:
        raise NotFoundError("Safety event not found.")

    purpose = "sos_audio_recording" if event.event_type == "sos" else "duress_audio_recording"
    if not await has_active_consent(db, subject_type="user", subject_id=user_id, purpose=purpose):
        raise ConsentRequiredError(
            f"Explicit consent for '{purpose}' is required before storing safety audio.",
            details={"purpose": purpose},
        )
    safe_name, ext = validate_audio_upload(filename, content)

    if event.audio_storage_ref:
        await storage.delete(event.audio_storage_ref)

    event.audio_storage_ref = await storage.save_encrypted(
        content,
        namespace="safety_audio",
        extension=ext,
    )
    event.audio_filename = safe_name
    event.audio_retention_until = datetime.now(UTC) + timedelta(
        days=get_settings().SAFETY_AUDIO_RETENTION_DAYS
    )
    await db.commit()
    await db.refresh(event)
    d_map = await _load_deliveries(db, [event.id])
    return _to_response(event, d_map.get(event.id, []), lang=lang)


async def delete_safety_audio(
    db: AsyncSession,
    *,
    storage: StorageAdapter,
    event_id: uuid.UUID,
    user_id: uuid.UUID,
) -> None:
    event = (
        await db.execute(
            select(SafetyEvent).where(SafetyEvent.id == event_id, SafetyEvent.user_id == user_id)
        )
    ).scalar_one_or_none()
    if event is None:
        raise NotFoundError("Safety event not found.")
    if event.audio_storage_ref:
        await storage.delete(event.audio_storage_ref)
        event.audio_storage_ref = None
        event.audio_filename = None
        event.audio_retention_until = None
        await db.commit()


async def list_incoming_trusted_alerts(
    db: AsyncSession,
    *,
    recipient_user_id: uuid.UUID,
) -> list[IncomingTrustedAlertResponse]:
    """List active in-app SOS/duress alerts sent to a trusted contact."""
    rows = (
        await db.execute(
            select(AlertDelivery, SafetyEvent, PublicProfile.pseudonym_handle)
            .join(SafetyEvent, AlertDelivery.safety_event_id == SafetyEvent.id)
            .join(PublicProfile, PublicProfile.user_id == SafetyEvent.user_id)
            .where(
                AlertDelivery.recipient_user_id == recipient_user_id,
                AlertDelivery.recipient_type == "trusted_contact",
                SafetyEvent.status.notin_(["cancelled", "false_alarm", "resolved"]),
            )
            .order_by(desc(AlertDelivery.attempted_at))
        )
    ).all()
    return [
        IncomingTrustedAlertResponse(
            delivery_id=delivery.id,
            safety_event_id=event.id,
            event_type=event.event_type,
            event_status=event.status,
            delivery_status=delivery.delivery_status,
            sender_handle=handle,
            location_session_id=event.location_session_id,
            attempted_at=delivery.attempted_at,
            acknowledged_at=delivery.acknowledged_at,
        )
        for delivery, event, handle in rows
    ]
