"""Automated data retention and hard-deletion service (NFR-014)."""

import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.storage import StorageAdapter
from app.core.audit import record_audit_event
from app.core.config import Settings, get_settings
from app.modules.auth.models import RefreshToken
from app.modules.consent.models import ConsentRecord
from app.modules.location.models import LocationShareSession
from app.modules.rag.models import RagConversation
from app.modules.retention.schemas import RetentionSweepResponse
from app.modules.safety.models import NearbyResponderPresence, SafetyEvent
from app.modules.verification.models import VerificationEvidenceRef

logger = logging.getLogger(__name__)


async def run_retention_sweep(
    db: AsyncSession,
    storage: StorageAdapter,
    *,
    now: datetime | None = None,
    settings: Settings | None = None,
) -> RetentionSweepResponse:
    """Execute an idempotent retention & hard-deletion sweep across all TTL-bound entities."""
    cfg = settings or get_settings()
    ref_now = now or datetime.now(UTC)
    result = RetentionSweepResponse(ran_at=ref_now)

    # 1. Mark active location share sessions past expires_at as expired, then hard-delete
    #    sessions past the post-expiry retention grace window.
    mark_res = await db.execute(
        update(LocationShareSession)
        .where(
            LocationShareSession.status == "active",
            LocationShareSession.expires_at <= ref_now,
        )
        .values(status="expired", stopped_at=ref_now)
    )
    result.expired_location_sessions_marked = int(mark_res.rowcount or 0)

    loc_cutoff = ref_now - timedelta(hours=cfg.LOCATION_SESSION_RETENTION_HOURS)
    loc_del_res = await db.execute(
        delete(LocationShareSession).where(LocationShareSession.expires_at <= loc_cutoff)
    )
    result.purged_location_sessions = int(loc_del_res.rowcount or 0)

    # 2. Hard-delete expired or revoked refresh tokens past retention window.
    token_cutoff = ref_now - timedelta(days=cfg.REFRESH_TOKEN_RETENTION_DAYS)
    token_del_res = await db.execute(
        delete(RefreshToken).where(
            or_(
                RefreshToken.expires_at <= token_cutoff,
                (RefreshToken.revoked_at.is_not(None)) & (RefreshToken.revoked_at <= token_cutoff),
            )
        )
    )
    result.purged_refresh_tokens = int(token_del_res.rowcount or 0)

    # 3. Hard-delete TTL-bound verification evidence from storage first, then DB.
    ev_rows = (
        await db.execute(
            select(VerificationEvidenceRef).where(
                VerificationEvidenceRef.retention_until.is_not(None),
                VerificationEvidenceRef.retention_until <= ref_now,
            )
        )
    ).scalars().all()
    for ev in ev_rows:
        try:
            await storage.delete(ev.storage_ref)
            await db.delete(ev)
            result.purged_verification_evidence += 1
        except Exception:
            logger.exception("Failed deleting expired verification evidence %s", ev.id)
            result.storage_delete_errors += 1

    # 4. Purge TTL-bound SOS/Duress audio clips from storage and clear refs.
    safety_cutoff = ref_now - timedelta(days=cfg.SAFETY_AUDIO_RETENTION_DAYS)
    safety_rows = (
        await db.execute(
            select(SafetyEvent).where(
                SafetyEvent.audio_storage_ref.is_not(None),
                or_(
                    (SafetyEvent.audio_retention_until.is_not(None))
                    & (SafetyEvent.audio_retention_until <= ref_now),
                    (SafetyEvent.audio_retention_until.is_(None))
                    & (SafetyEvent.created_at <= safety_cutoff),
                ),
            )
        )
    ).scalars().all()
    for event in safety_rows:
        if not event.audio_storage_ref:
            continue
        try:
            await storage.delete(event.audio_storage_ref)
            event.audio_storage_ref = None
            event.audio_filename = None
            event.audio_retention_until = None
            result.purged_safety_audio += 1
        except Exception:
            logger.exception("Failed deleting expired safety audio for event %s", event.id)
            result.storage_delete_errors += 1

    # 5. Hard-delete withdrawn consent records past grace window (leave SelfAssessmentRecord
    #    rows under explicit user deletion control).
    consent_cutoff = ref_now - timedelta(days=cfg.WITHDRAWN_CONSENT_PURGE_DAYS)
    consent_del_res = await db.execute(
        delete(ConsentRecord).where(
            ConsentRecord.granted.is_(False),
            ConsentRecord.withdrawn_at.is_not(None),
            ConsentRecord.withdrawn_at <= consent_cutoff,
        )
    )
    result.purged_withdrawn_consents = int(consent_del_res.rowcount or 0)

    # 6. Hard-delete expired/inactive nearby responder presence coordinates and scrub anchors
    #    on ended safety events (FR-104 privacy minimization).
    presence_del_res = await db.execute(
        delete(NearbyResponderPresence).where(
            or_(
                NearbyResponderPresence.expires_at <= ref_now,
                NearbyResponderPresence.is_available.is_(False),
            )
        )
    )
    result.purged_nearby_presences = int(presence_del_res.rowcount or 0)
    await db.execute(
        update(SafetyEvent)
        .where(
            SafetyEvent.status.in_(("cancelled", "false_alarm", "resolved")),
            SafetyEvent.anchor_lat_encrypted.is_not(None),
        )
        .values(anchor_lat_encrypted=None, anchor_lng_encrypted=None)
    )

    # 7. Hard-delete expired RAG chat conversations past TTL (cascade deletes rag_messages).
    rag_del_res = await db.execute(
        delete(RagConversation).where(RagConversation.expires_at <= ref_now)
    )
    result.purged_rag_conversations = int(rag_del_res.rowcount or 0)

    await record_audit_event(
        db,
        actor_type="system",
        actor_id=None,
        actor_role="retention_worker",
        action="retention.sweep_completed",
        resource_type="retention_sweep",
        metadata_safe={
            "expired_location_sessions_marked": result.expired_location_sessions_marked,
            "purged_location_sessions": result.purged_location_sessions,
            "purged_refresh_tokens": result.purged_refresh_tokens,
            "purged_verification_evidence": result.purged_verification_evidence,
            "purged_safety_audio": result.purged_safety_audio,
            "purged_withdrawn_consents": result.purged_withdrawn_consents,
            "purged_nearby_presences": result.purged_nearby_presences,
            "purged_rag_conversations": result.purged_rag_conversations,
            "storage_delete_errors": result.storage_delete_errors,
        },
    )
    await db.commit()
    return result
