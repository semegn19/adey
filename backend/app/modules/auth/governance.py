"""Self-service user data export and permanent account deletion (FR-154, NFR-014)."""

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.storage import StorageAdapter
from app.core.audit import record_audit_event
from app.modules.auth.models import PublicProfile, UserAccount
from app.modules.auth.service import get_public_profile_view
from app.modules.consent.models import ConsentRecord
from app.modules.diary.models import IncidentDiaryEntry
from app.modules.diary.service import list_diary_entries
from app.modules.directory.models import AssistanceRequest
from app.modules.directory.service import list_my_assistance_requests
from app.modules.rag.models import RagConversation
from app.modules.resources.models import ResourceBookmark
from app.modules.safety.models import SafetyEvent
from app.modules.self_care.models import MoodCheckIn, SelfAssessmentRecord
from app.modules.trusted_contacts.service import list_trusted_contacts
from app.modules.verification.models import VerificationApplication, VerificationEvidenceRef


async def export_user_data(
    db: AsyncSession,
    *,
    account: UserAccount,
) -> dict[str, Any]:
    """Assemble a portable JSON export for the authenticated account."""
    profile_row = (
        await db.execute(select(PublicProfile).where(PublicProfile.user_id == account.id))
    ).scalar_one_or_none()
    public_profile = (
        (await get_public_profile_view(db, profile_id=profile_row.id)).model_dump(mode="json")
        if profile_row is not None
        else None
    )

    consent_rows = (
        (
            await db.execute(
                select(ConsentRecord)
                .where(ConsentRecord.subject_type == "user", ConsentRecord.subject_id == account.id)
                .order_by(ConsentRecord.granted_at.desc())
            )
        )
        .scalars()
        .all()
    )
    bookmark_rows = (
        (
            await db.execute(
                select(ResourceBookmark).where(
                    ResourceBookmark.subject_type == "user",
                    ResourceBookmark.subject_id == account.id,
                )
            )
        )
        .scalars()
        .all()
    )
    mood_rows = (
        (
            await db.execute(
                select(MoodCheckIn).where(
                    MoodCheckIn.subject_type == "user",
                    MoodCheckIn.subject_id == account.id,
                )
            )
        )
        .scalars()
        .all()
    )
    diary_entries = await list_diary_entries(db, user_id=account.id)
    contacts = await list_trusted_contacts(db, owner_user_id=account.id)
    assistance_requests = await list_my_assistance_requests(db, user_id=account.id)

    return {
        "exported_at": datetime.now(UTC).isoformat(),
        "notice": (
            "This archive contains private account records exported at your request. "
            "Store it in a secure location."
        ),
        "account": {
            "id": str(account.id),
            "phone": account.phone,
            "email": account.email,
            "roles": list(account.roles),
            "is_fayda_verified_dummy": account.is_fayda_verified_dummy,
            "safety_pledge_accepted_at": (
                account.safety_pledge_accepted_at.isoformat()
                if account.safety_pledge_accepted_at
                else None
            ),
            "preferred_lang": account.preferred_lang,
            "camouflage_enabled": account.camouflage_enabled,
            "created_at": account.created_at.isoformat(),
        },
        "public_profile": public_profile,
        "consents": [
            {
                "purpose": row.purpose,
                "policy_version": row.policy_version,
                "granted": row.granted,
                "granted_at": row.granted_at.isoformat(),
                "withdrawn_at": row.withdrawn_at.isoformat() if row.withdrawn_at else None,
            }
            for row in consent_rows
        ],
        "resource_bookmarks_count": len(bookmark_rows),
        "mood_checkins_count": len(mood_rows),
        "diary_entries": [entry.model_dump(mode="json") for entry in diary_entries],
        "trusted_contacts": [contact.model_dump(mode="json") for contact in contacts],
        "assistance_requests": [req.model_dump(mode="json") for req in assistance_requests],
    }


async def delete_user_account(
    db: AsyncSession,
    storage: StorageAdapter,
    *,
    account: UserAccount,
) -> None:
    """Hard-delete user account, owned media blobs, and non-FK subject records."""
    user_id = account.id

    diary_keys = (
        (
            await db.execute(
                select(IncidentDiaryEntry.audio_storage_ref).where(
                    IncidentDiaryEntry.user_id == user_id,
                    IncidentDiaryEntry.audio_storage_ref.is_not(None),
                )
            )
        )
        .scalars()
        .all()
    )
    safety_keys = (
        (
            await db.execute(
                select(SafetyEvent.audio_storage_ref).where(
                    SafetyEvent.user_id == user_id,
                    SafetyEvent.audio_storage_ref.is_not(None),
                )
            )
        )
        .scalars()
        .all()
    )
    evidence_keys = (
        (
            await db.execute(
                select(VerificationEvidenceRef.storage_ref)
                .join(
                    VerificationApplication,
                    VerificationEvidenceRef.application_id == VerificationApplication.id,
                )
                .where(VerificationApplication.applicant_user_id == user_id)
            )
        )
        .scalars()
        .all()
    )

    for key in [*diary_keys, *safety_keys, *evidence_keys]:
        if key:
            try:
                await storage.delete(key)
            except Exception:
                # Never block account deletion if an old blob was already removed.
                pass

    await db.execute(
        delete(ConsentRecord).where(
            ConsentRecord.subject_type == "user",
            ConsentRecord.subject_id == user_id,
        )
    )
    await db.execute(
        delete(SelfAssessmentRecord).where(
            SelfAssessmentRecord.subject_type == "user",
            SelfAssessmentRecord.subject_id == user_id,
        )
    )
    await db.execute(
        delete(MoodCheckIn).where(
            MoodCheckIn.subject_type == "user",
            MoodCheckIn.subject_id == user_id,
        )
    )
    await db.execute(
        delete(ResourceBookmark).where(
            ResourceBookmark.subject_type == "user",
            ResourceBookmark.subject_id == user_id,
        )
    )
    rag_convs = (
        (
            await db.execute(
                select(RagConversation).where(
                    RagConversation.subject_type == "user",
                    RagConversation.subject_id == user_id,
                )
            )
        )
        .scalars()
        .all()
    )
    for conv in rag_convs:
        await db.delete(conv)

    await db.execute(
        delete(AssistanceRequest).where(
            AssistanceRequest.requester_type == "user",
            AssistanceRequest.requester_id == user_id,
        )
    )

    await record_audit_event(
        db,
        actor_type="user",
        actor_id=user_id,
        actor_role="user",
        action="auth.account_deleted",
        resource_type="user_account",
        resource_id=user_id,
        metadata_safe={},
    )

    await db.delete(account)
    await db.commit()
