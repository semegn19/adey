"""Integration tests for automated data retention & hard-deletion sweeps (NFR-014)."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.storage import LocalEncryptedStorageAdapter
from app.core.security import hash_password
from app.modules.auth.models import PublicProfile, RefreshToken, UserAccount
from app.modules.consent.models import ConsentRecord
from app.modules.location.models import LocationShareSession
from app.modules.safety.models import SafetyEvent
from app.modules.self_care.models import SelfAssessmentRecord
from app.modules.verification.models import VerificationApplication, VerificationEvidenceRef


async def test_retention_sweep_purges_expired_records_and_files(
    pg_client: AsyncClient,
    pg_db_session: tuple[AsyncSession, Path],
) -> None:
    db, tmp_path = pg_db_session
    storage = LocalEncryptedStorageAdapter(base_dir=tmp_path)
    now = datetime.now(UTC)

    admin = UserAccount(
        phone="+251911990001",
        password_hash=hash_password("AdminPass123!"),
        roles=["platform_admin"],
        preferred_lang="en",
    )
    user = UserAccount(
        phone="+251911990002",
        password_hash=hash_password("UserPass123!"),
        roles=["user"],
        preferred_lang="en",
    )
    db.add_all([admin, user])
    await db.flush()
    db.add_all(
        [
            PublicProfile(user_id=admin.id, pseudonym_handle="ret_admin", avatar_seed="s1"),
            PublicProfile(user_id=user.id, pseudonym_handle="ret_user", avatar_seed="s2"),
        ]
    )
    await db.flush()

    # 1. Expired location sessions (1 just expired -> marked; 1 past retention -> hard-deleted)
    just_expired_loc = LocationShareSession(
        owner_user_id=user.id,
        purpose="walking_buddy",
        recipient_user_ids=[],
        status="active",
        expires_at=now - timedelta(minutes=5),
    )
    old_loc = LocationShareSession(
        owner_user_id=user.id,
        purpose="walking_buddy",
        recipient_user_ids=[],
        status="expired",
        expires_at=now - timedelta(hours=30),
    )
    db.add_all([just_expired_loc, old_loc])

    # 2. Old expired refresh token + still-valid refresh token
    old_token = RefreshToken(
        user_id=user.id,
        family_id=user.id,
        token_hash="old-hash-1",
        expires_at=now - timedelta(days=10),
    )
    fresh_token = RefreshToken(
        user_id=user.id,
        family_id=user.id,
        token_hash="fresh-hash-1",
        expires_at=now + timedelta(days=10),
    )
    db.add_all([old_token, fresh_token])

    # 3. Expired verification evidence + file
    ev_ref = await storage.save_encrypted(
        b"id-card-bytes",
        namespace="verification",
        extension="png",
    )
    ver_app = VerificationApplication(
        applicant_user_id=user.id,
        target_type="professional",
        target_id=user.id,
        status="approved",
    )
    db.add(ver_app)
    await db.flush()
    ev_row = VerificationEvidenceRef(
        application_id=ver_app.id,
        evidence_type="license",
        storage_ref=ev_ref,
        original_filename="license.png",
        retention_until=now - timedelta(days=1),
    )
    db.add(ev_row)

    # 4. Expired SOS audio + file
    sos_ref = await storage.save_encrypted(b"sos-audio", namespace="safety_audio", extension="ogg")
    safety_event = SafetyEvent(
        user_id=user.id,
        event_type="sos",
        trigger_method="tap",
        status="resolved",
        audio_storage_ref=sos_ref,
        audio_filename="sos.ogg",
        audio_retention_until=now - timedelta(days=1),
    )
    db.add(safety_event)

    # 5. Old withdrawn consent + saved self-assessment (must remain under user deletion control)
    withdrawn_consent = ConsentRecord(
        subject_type="user",
        subject_id=user.id,
        purpose="self_assessment_save",
        granted=False,
        policy_version="2026-11-v1",
        withdrawn_at=now - timedelta(days=45),
    )
    saved_assessment = SelfAssessmentRecord(
        subject_type="user",
        subject_id=user.id,
        template_version="v1",
        responses_encrypted="encrypted-payload",
        reflection_band="moderate",
    )
    db.add_all([withdrawn_consent, saved_assessment])
    await db.commit()

    # Non-admin forbidden
    user_login = await pg_client.post(
        "/api/v1/auth/login",
        json={"identifier": "+251911990002", "password": "UserPass123!"},
    )
    assert user_login.status_code == 200
    user_token = user_login.json()["access_token"]
    forbidden = await pg_client.post(
        "/api/v1/admin/retention/sweep",
        headers={"Authorization": f"Bearer {user_token}"},
    )
    assert forbidden.status_code == 403

    # Admin triggers sweep
    admin_login = await pg_client.post(
        "/api/v1/auth/login",
        json={"identifier": "+251911990001", "password": "AdminPass123!"},
    )
    assert admin_login.status_code == 200
    admin_token = admin_login.json()["access_token"]

    sweep = await pg_client.post(
        "/api/v1/admin/retention/sweep",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert sweep.status_code == 200
    data = sweep.json()
    assert data["expired_location_sessions_marked"] == 1
    assert data["purged_location_sessions"] == 1
    assert data["purged_refresh_tokens"] == 1
    assert data["purged_verification_evidence"] == 1
    assert data["purged_safety_audio"] == 1
    assert data["purged_withdrawn_consents"] == 1
    assert data["storage_delete_errors"] == 0

    # Encrypted files removed from storage
    assert not (tmp_path / ev_ref).exists()
    assert not (tmp_path / sos_ref).exists()

    # SelfAssessmentRecord remains intact under user deletion control
    remaining_assessments = (await db.execute(select(SelfAssessmentRecord))).scalars().all()
    assert len(remaining_assessments) == 1

    # Standard "admin" role (as seeded in app.seed) is also authorized
    std_admin = UserAccount(
        phone="+251911990003",
        password_hash=hash_password("AdminPass123!"),
        roles=["user", "admin"],
        preferred_lang="en",
    )
    db.add(std_admin)
    await db.flush()
    db.add(PublicProfile(user_id=std_admin.id, pseudonym_handle="ret_std_admin", avatar_seed="s3"))
    await db.commit()
    std_login = await pg_client.post(
        "/api/v1/auth/login",
        json={"identifier": "+251911990003", "password": "AdminPass123!"},
    )
    assert std_login.status_code == 200
    std_sweep = await pg_client.post(
        "/api/v1/admin/retention/sweep",
        headers={"Authorization": f"Bearer {std_login.json()['access_token']}"},
    )
    assert std_sweep.status_code == 200
