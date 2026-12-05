"""SOS & Duress safety API endpoints (F-08, F-09)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, Header, Query, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.notifications import NotificationAdapter
from app.adapters.storage import StorageAdapter, get_storage_adapter
from app.core.database import get_db
from app.core.dependencies import (
    ActorContext,
    require_consent,
    require_not_suspended,
    require_registered_user,
    require_restricted_eligible,
)
from app.core.i18n import pick_language
from app.core.uploads import MAX_AUDIO_UPLOAD_BYTES, read_bounded_upload
from app.modules.safety.nearby_service import (
    get_responder_presence,
    list_nearby_alerts,
    report_nearby_alert_abuse,
    respond_to_nearby_alert,
    update_nearby_live_distance,
    update_responder_presence,
)
from app.modules.safety.schemas import (
    DuressPinRequest,
    IncomingTrustedAlertResponse,
    NearbyAlertReportRequest,
    NearbyAlertRespondRequest,
    NearbyAlertResponse,
    NearbyLiveDistanceResponse,
    NearbyLiveDistanceUpdateRequest,
    NearbyPresenceResponse,
    NearbyPresenceUpdateRequest,
    SafetyCancelRequest,
    SafetyEventResponse,
    SafetyTriggerRequest,
)
from app.modules.safety.service import (
    acknowledge_safety_delivery,
    attach_safety_audio,
    cancel_or_mark_false_alarm,
    delete_safety_audio,
    get_safety_event,
    list_incoming_trusted_alerts,
    list_my_safety_events,
    repeat_safety_ping,
    set_duress_pin,
    trigger_safety_event,
)
from app.modules.trusted_contacts.router import get_notification_adapter

safety_router = APIRouter(prefix="/safety", tags=["safety-sos-duress"])


@safety_router.put("/duress-pin", status_code=status.HTTP_204_NO_CONTENT)
async def configure_duress_pin(
    payload: DuressPinRequest,
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> None:
    """Configure or update a separate duress stop PIN after re-authentication (FR-092)."""
    assert actor.account is not None
    await set_duress_pin(
        db,
        account=actor.account,
        duress_pin=payload.duress_pin,
        current_password=payload.current_password,
        current_duress_pin=payload.current_duress_pin,
    )


@safety_router.post(
    "/sos",
    response_model=SafetyEventResponse,
    status_code=status.HTTP_201_CREATED,
)
async def trigger_sos(
    payload: SafetyTriggerRequest,
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    notifier: Annotated[NotificationAdapter, Depends(get_notification_adapter)],
    lang: Annotated[str | None, Query()] = None,
    accept_language: Annotated[str | None, Header(alias="Accept-Language")] = None,
) -> SafetyEventResponse:
    """Trigger an SOS alert with honest delivery tracking (FR-100 to FR-106)."""
    resolved = pick_language(
        lang_param=lang,
        accept_language=accept_language,
        actor_lang=actor.preferred_lang,
    )
    return await trigger_safety_event(
        db,
        user_id=actor.subject_id,
        event_type="sos",
        trigger_method=payload.trigger_method,
        location_session_id=payload.location_session_id,
        note=payload.note,
        notifier=notifier,
        notify_nearby_users=payload.notify_nearby_users,
        nearby_radius_meters=payload.nearby_radius_meters,
        lat=payload.lat,
        lng=payload.lng,
        region=payload.region,
        lang=resolved,
    )


@safety_router.post(
    "/duress",
    response_model=SafetyEventResponse,
    status_code=status.HTTP_201_CREATED,
)
async def trigger_duress(
    payload: SafetyTriggerRequest,
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    notifier: Annotated[NotificationAdapter, Depends(get_notification_adapter)],
    lang: Annotated[str | None, Query()] = None,
    accept_language: Annotated[str | None, Header(alias="Accept-Language")] = None,
) -> SafetyEventResponse:
    """Trigger a discreet duress signal (FR-090 to FR-094)."""
    resolved = pick_language(
        lang_param=lang,
        accept_language=accept_language,
        actor_lang=actor.preferred_lang,
    )
    return await trigger_safety_event(
        db,
        user_id=actor.subject_id,
        event_type="duress",
        trigger_method=payload.trigger_method,
        location_session_id=payload.location_session_id,
        note=payload.note,
        notifier=notifier,
        notify_nearby_users=payload.notify_nearby_users,
        nearby_radius_meters=payload.nearby_radius_meters,
        lat=payload.lat,
        lng=payload.lng,
        region=payload.region,
        lang=resolved,
    )


@safety_router.get("/events", response_model=list[SafetyEventResponse])
async def get_my_safety_events(
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    lang: Annotated[str | None, Query()] = None,
    accept_language: Annotated[str | None, Header(alias="Accept-Language")] = None,
) -> list[SafetyEventResponse]:
    """List SOS and duress events owned by the caller."""
    resolved = pick_language(
        lang_param=lang,
        accept_language=accept_language,
        actor_lang=actor.preferred_lang,
    )
    return await list_my_safety_events(db, user_id=actor.subject_id, lang=resolved)


@safety_router.get("/incoming", response_model=list[IncomingTrustedAlertResponse])
async def get_my_incoming_trusted_alerts(
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[IncomingTrustedAlertResponse]:
    """List active alerts delivered to the caller as an in-app trusted contact."""
    return await list_incoming_trusted_alerts(db, recipient_user_id=actor.subject_id)


@safety_router.get("/events/{event_id}", response_model=SafetyEventResponse)
async def read_safety_event(
    event_id: uuid.UUID,
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    lang: Annotated[str | None, Query()] = None,
    accept_language: Annotated[str | None, Header(alias="Accept-Language")] = None,
) -> SafetyEventResponse:
    """View details and delivery statuses for a specific safety event."""
    resolved = pick_language(
        lang_param=lang,
        accept_language=accept_language,
        actor_lang=actor.preferred_lang,
    )
    return await get_safety_event(db, event_id=event_id, user_id=actor.subject_id, lang=resolved)


@safety_router.post("/events/{event_id}/repeat-ping", response_model=SafetyEventResponse)
async def repeat_event_notifications(
    event_id: uuid.UUID,
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    notifier: Annotated[NotificationAdapter, Depends(get_notification_adapter)],
    lang: Annotated[str | None, Query()] = None,
    accept_language: Annotated[str | None, Header(alias="Accept-Language")] = None,
) -> SafetyEventResponse:
    """Trigger repeated notification delivery while an alert remains unresolved (FR-107)."""
    resolved = pick_language(
        lang_param=lang,
        accept_language=accept_language,
        actor_lang=actor.preferred_lang,
    )
    return await repeat_safety_ping(
        db,
        event_id=event_id,
        user_id=actor.subject_id,
        notifier=notifier,
        lang=resolved,
    )


@safety_router.post("/events/{event_id}/cancel", response_model=SafetyEventResponse)
async def cancel_safety_event(
    event_id: uuid.UUID,
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    payload: SafetyCancelRequest | None = None,
    lang: Annotated[str | None, Query()] = None,
    accept_language: Annotated[str | None, Header(alias="Accept-Language")] = None,
) -> SafetyEventResponse:
    """Cancel an active SOS or duress event (requires duress_pin if configured for duress)."""
    assert actor.account is not None
    resolved = pick_language(
        lang_param=lang,
        accept_language=accept_language,
        actor_lang=actor.preferred_lang,
    )
    return await cancel_or_mark_false_alarm(
        db,
        event_id=event_id,
        account=actor.account,
        new_status="cancelled",
        duress_pin=payload.duress_pin if payload else None,
        lang=resolved,
    )


@safety_router.post("/events/{event_id}/false-alarm", response_model=SafetyEventResponse)
async def mark_false_alarm(
    event_id: uuid.UUID,
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    payload: SafetyCancelRequest | None = None,
    lang: Annotated[str | None, Query()] = None,
    accept_language: Annotated[str | None, Header(alias="Accept-Language")] = None,
) -> SafetyEventResponse:
    """Mark an SOS or duress event as a false alarm."""
    assert actor.account is not None
    resolved = pick_language(
        lang_param=lang,
        accept_language=accept_language,
        actor_lang=actor.preferred_lang,
    )
    return await cancel_or_mark_false_alarm(
        db,
        event_id=event_id,
        account=actor.account,
        new_status="false_alarm",
        duress_pin=payload.duress_pin if payload else None,
        lang=resolved,
    )


@safety_router.post("/events/{event_id}/acknowledge", response_model=SafetyEventResponse)
async def acknowledge_alert(
    event_id: uuid.UUID,
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    lang: Annotated[str | None, Query()] = None,
    accept_language: Annotated[str | None, Header(alias="Accept-Language")] = None,
) -> SafetyEventResponse:
    """In-app trusted contact acknowledges receipt of an alert delivery (FR-105)."""
    resolved = pick_language(
        lang_param=lang,
        accept_language=accept_language,
        actor_lang=actor.preferred_lang,
    )
    return await acknowledge_safety_delivery(
        db,
        event_id=event_id,
        recipient_user_id=actor.subject_id,
        lang=resolved,
    )


@safety_router.post("/events/{event_id}/audio", response_model=SafetyEventResponse)
async def upload_safety_audio(
    event_id: uuid.UUID,
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    storage: Annotated[StorageAdapter, Depends(get_storage_adapter)],
    file: Annotated[UploadFile, File(...)],
    lang: Annotated[str | None, Query()] = None,
    accept_language: Annotated[str | None, Header(alias="Accept-Language")] = None,
) -> SafetyEventResponse:
    """Attach encrypted SOS/duress audio clip (requires explicit audio consent, FR-108)."""
    content = await read_bounded_upload(file, max_bytes=MAX_AUDIO_UPLOAD_BYTES)
    resolved = pick_language(
        lang_param=lang,
        accept_language=accept_language,
        actor_lang=actor.preferred_lang,
    )
    return await attach_safety_audio(
        db,
        storage=storage,
        event_id=event_id,
        user_id=actor.subject_id,
        filename=file.filename or "safety.ogg",
        content=content,
        lang=resolved,
    )


@safety_router.delete("/events/{event_id}/audio", status_code=status.HTTP_204_NO_CONTENT)
async def remove_safety_audio(
    event_id: uuid.UUID,
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    storage: Annotated[StorageAdapter, Depends(get_storage_adapter)],
) -> None:
    """Delete encrypted safety audio clip."""
    await delete_safety_audio(
        db,
        storage=storage,
        event_id=event_id,
        user_id=actor.subject_id,
    )


@safety_router.put("/nearby/presence", response_model=NearbyPresenceResponse)
async def set_nearby_presence(
    payload: NearbyPresenceUpdateRequest,
    actor: Annotated[ActorContext, Depends(require_restricted_eligible)],
    _not_suspended: Annotated[ActorContext, Depends(require_not_suspended)],
    _consent: Annotated[ActorContext, Depends(require_consent("nearby_sos_responder"))],
    db: Annotated[AsyncSession, Depends(get_db)],
    lang: Annotated[str | None, Query()] = None,
    accept_language: Annotated[str | None, Header(alias="Accept-Language")] = None,
) -> NearbyPresenceResponse:
    """Opt in/refresh coarse temporary availability for nearby SOS alerts (FR-104)."""
    resolved = pick_language(
        lang_param=lang,
        accept_language=accept_language,
        actor_lang=actor.preferred_lang,
    )
    return await update_responder_presence(
        db, user_id=actor.subject_id, payload=payload, lang=resolved
    )


@safety_router.get("/nearby/presence", response_model=NearbyPresenceResponse)
async def read_nearby_presence(
    actor: Annotated[ActorContext, Depends(require_restricted_eligible)],
    db: Annotated[AsyncSession, Depends(get_db)],
    lang: Annotated[str | None, Query()] = None,
    accept_language: Annotated[str | None, Header(alias="Accept-Language")] = None,
) -> NearbyPresenceResponse:
    """Read caller's active nearby responder presence status."""
    resolved = pick_language(
        lang_param=lang,
        accept_language=accept_language,
        actor_lang=actor.preferred_lang,
    )
    return await get_responder_presence(db, user_id=actor.subject_id, lang=resolved)


@safety_router.get("/nearby/alerts", response_model=list[NearbyAlertResponse])
async def get_my_nearby_alerts(
    actor: Annotated[ActorContext, Depends(require_restricted_eligible)],
    _consent: Annotated[ActorContext, Depends(require_consent("nearby_sos_responder"))],
    db: Annotated[AsyncSession, Depends(get_db)],
    lang: Annotated[str | None, Query()] = None,
    accept_language: Annotated[str | None, Header(alias="Accept-Language")] = None,
) -> list[NearbyAlertResponse]:
    """List nearby SOS alerts delivered to this consented responder (FR-104)."""
    resolved = pick_language(
        lang_param=lang,
        accept_language=accept_language,
        actor_lang=actor.preferred_lang,
    )
    return await list_nearby_alerts(db, responder_user_id=actor.subject_id, lang=resolved)


@safety_router.post(
    "/nearby/alerts/{delivery_id}/respond",
    response_model=NearbyAlertResponse,
)
async def respond_nearby_alert(
    delivery_id: uuid.UUID,
    payload: NearbyAlertRespondRequest,
    actor: Annotated[ActorContext, Depends(require_restricted_eligible)],
    _not_suspended: Annotated[ActorContext, Depends(require_not_suspended)],
    _consent: Annotated[ActorContext, Depends(require_consent("nearby_sos_responder"))],
    db: Annotated[AsyncSession, Depends(get_db)],
    lang: Annotated[str | None, Query()] = None,
    accept_language: Annotated[str | None, Header(alias="Accept-Language")] = None,
) -> NearbyAlertResponse:
    """Acknowledge or decline a nearby SOS alert; reveals sender handle & live-distance opt-in."""
    resolved = pick_language(
        lang_param=lang,
        accept_language=accept_language,
        actor_lang=actor.preferred_lang,
    )
    return await respond_to_nearby_alert(
        db,
        delivery_id=delivery_id,
        responder_user_id=actor.subject_id,
        payload=payload,
        lang=resolved,
    )


@safety_router.post(
    "/nearby/alerts/{delivery_id}/distance-update",
    response_model=NearbyLiveDistanceResponse,
)
async def post_nearby_live_distance(
    delivery_id: uuid.UUID,
    payload: NearbyLiveDistanceUpdateRequest,
    actor: Annotated[ActorContext, Depends(require_restricted_eligible)],
    _consent: Annotated[ActorContext, Depends(require_consent("nearby_sos_responder"))],
    db: Annotated[AsyncSession, Depends(get_db)],
    lang: Annotated[str | None, Query()] = None,
    accept_language: Annotated[str | None, Header(alias="Accept-Language")] = None,
) -> NearbyLiveDistanceResponse:
    """Update live approach distance for an acknowledged nearby alert when agreed (FR-104)."""
    resolved = pick_language(
        lang_param=lang,
        accept_language=accept_language,
        actor_lang=actor.preferred_lang,
    )
    return await update_nearby_live_distance(
        db,
        delivery_id=delivery_id,
        responder_user_id=actor.subject_id,
        payload=payload,
        lang=resolved,
    )


@safety_router.post(
    "/nearby/alerts/{delivery_id}/report",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def report_nearby_alert(
    delivery_id: uuid.UUID,
    payload: NearbyAlertReportRequest,
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> None:
    """Flag a suspicious or abusive nearby SOS alert and optionally block sender."""
    await report_nearby_alert_abuse(
        db,
        delivery_id=delivery_id,
        responder_user_id=actor.subject_id,
        payload=payload,
    )
