"""Phase 1 integration tests against PostgreSQL: Auth, Guest, Consent, Verification."""

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import AuditEvent
from app.modules.auth.models import UserAccount
from app.seed import seed_demo_data


async def test_guest_session_and_registered_gate(pg_client: AsyncClient) -> None:
    guest_resp = await pg_client.post("/api/v1/auth/guest", json={"preferred_lang": "am"})
    assert guest_resp.status_code == 200
    guest_data = guest_resp.json()
    assert guest_data["preferred_lang"] == "am"
    headers = {"Authorization": f"Bearer {guest_data['guest_token']}"}

    # Guest can inspect and grant consent
    cat_resp = await pg_client.get("/api/v1/consents/catalogue")
    assert cat_resp.status_code == 200
    assert any(item["purpose"] == "location_discovery" for item in cat_resp.json())

    grant_resp = await pg_client.post(
        "/api/v1/consents",
        headers=headers,
        json={"purpose": "location_discovery", "policy_version": "2026-11-v1"},
    )
    assert grant_resp.status_code == 200
    assert grant_resp.json()["granted"] is True

    # Guest is rejected from registered-only endpoints
    me_resp = await pg_client.get("/api/v1/me/account", headers=headers)
    assert me_resp.status_code == 403


async def test_register_requires_phone_or_email_and_separates_public_profile(
    pg_client: AsyncClient,
) -> None:
    # Username/password-only signup without phone or email must fail validation
    bad_resp = await pg_client.post(
        "/api/v1/auth/register",
        json={"password": "StrongPassword123!", "pseudonym_handle": "only_handle"},
    )
    assert bad_resp.status_code == 422

    # Phone-primary registration with Ethiopian 09... format + optional email
    reg_resp = await pg_client.post(
        "/api/v1/auth/register",
        json={
            "phone": "0911223344",
            "email": "survivor.private@example.com",
            "password": "StrongPassword123!",
            "pseudonym_handle": "lotus_spark",
        },
    )
    assert reg_resp.status_code == 201
    reg_data = reg_resp.json()
    assert reg_data["pseudonym_handle"] == "lotus_spark"

    # Login via normalized +251 format
    login_resp = await pg_client.post(
        "/api/v1/auth/login",
        json={"identifier": "+251911223344", "password": "StrongPassword123!"},
    )
    assert login_resp.status_code == 200

    # Public profile endpoint never leaks phone, email, or roles
    pub_resp = await pg_client.get(f"/api/v1/profiles/{reg_data['public_profile_id']}")
    assert pub_resp.status_code == 200
    pub_json = pub_resp.json()
    assert pub_json["pseudonym_handle"] == "lotus_spark"
    assert "phone" not in pub_json
    assert "email" not in pub_json
    assert "roles" not in pub_json


async def test_refresh_rotation_reuse_detection_and_quick_lock(
    pg_client: AsyncClient,
    pg_db_session: tuple[AsyncSession, object],
) -> None:
    session, _ = pg_db_session
    reg = (
        await pg_client.post(
            "/api/v1/auth/register",
            json={"phone": "+251911334455", "password": "StrongPassword123!"},
        )
    ).json()

    old_refresh = reg["refresh_token"]
    rot_resp = await pg_client.post("/api/v1/auth/refresh", json={"refresh_token": old_refresh})
    assert rot_resp.status_code == 200
    new_refresh = rot_resp.json()["refresh_token"]
    assert new_refresh != old_refresh

    # Replaying old_refresh must fail and revoke the entire family (including new_refresh)
    replay_resp = await pg_client.post("/api/v1/auth/refresh", json={"refresh_token": old_refresh})
    assert replay_resp.status_code == 401

    revoked_new_resp = await pg_client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": new_refresh},
    )
    assert revoked_new_resp.status_code == 401

    # Audit event recorded for token reuse
    events = (
        await session.execute(
            select(AuditEvent).where(AuditEvent.action == "auth.token_reuse_detected")
        )
    ).scalars().all()
    assert len(events) == 1

    # Fresh login + quick-lock revokes refresh tokens AND access JWTs immediately (token_version)
    login2 = (
        await pg_client.post(
            "/api/v1/auth/login",
            json={"identifier": "+251911334455", "password": "StrongPassword123!"},
        )
    ).json()
    acc_headers2 = {"Authorization": f"Bearer {login2['access_token']}"}
    assert (await pg_client.get("/api/v1/me/account", headers=acc_headers2)).status_code == 200

    lock_resp = await pg_client.post(
        "/api/v1/auth/quick-lock",
        headers=acc_headers2,
    )
    assert lock_resp.status_code == 200
    assert lock_resp.json()["revoked_sessions"] >= 1

    # Immediate access-JWT revocation (no 15-minute window)
    assert (await pg_client.get("/api/v1/me/account", headers=acc_headers2)).status_code == 401

    after_lock = await pg_client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": login2["refresh_token"]},
    )
    assert after_lock.status_code == 401


async def test_consent_grant_and_withdrawal(pg_client: AsyncClient) -> None:
    reg = (
        await pg_client.post(
            "/api/v1/auth/register",
            json={"phone": "+251911445566", "password": "StrongPassword123!"},
        )
    ).json()
    headers = {"Authorization": f"Bearer {reg['access_token']}"}

    grant = await pg_client.post(
        "/api/v1/consents",
        headers=headers,
        json={"purpose": "incident_diary_audio", "policy_version": "2026-11-v1"},
    )
    assert grant.status_code == 200
    assert grant.json()["granted"] is True

    withdraw = await pg_client.post(
        "/api/v1/consents/incident_diary_audio/withdraw",
        headers=headers,
    )
    assert withdraw.status_code == 200
    w_data = withdraw.json()
    assert w_data["granted"] is False
    assert "retention_explanation" in w_data

    statuses = (await pg_client.get("/api/v1/consents", headers=headers)).json()
    diary_status = next(item for item in statuses if item["purpose"] == "incident_diary_audio")
    assert diary_status["granted"] is False


async def test_human_verification_workflow_and_evidence_access(
    pg_client: AsyncClient,
    pg_db_session: tuple[AsyncSession, object],
) -> None:
    session, _ = pg_db_session
    await seed_demo_data(session)

    # Register a professional applicant
    applicant = (
        await pg_client.post(
            "/api/v1/auth/register",
            json={"phone": "+251911556677", "password": "StrongPassword123!"},
        )
    ).json()
    app_headers = {"Authorization": f"Bearer {applicant['access_token']}"}

    # Unrelated regular user
    other = (
        await pg_client.post(
            "/api/v1/auth/register",
            json={"phone": "+251911667788", "password": "StrongPassword123!"},
        )
    ).json()
    other_headers = {"Authorization": f"Bearer {other['access_token']}"}

    # Login seeded human verifier
    verifier = (
        await pg_client.post(
            "/api/v1/auth/login",
            json={"identifier": "+251900000002", "password": "VerifierDemo!2026"},
        )
    ).json()
    ver_headers = {"Authorization": f"Bearer {verifier['access_token']}"}

    # Submit professional application
    apply_resp = await pg_client.post(
        "/api/v1/verification/apply/professional",
        headers=app_headers,
        json={
            "specialty": "legal",
            "license_number_ref": "ETH-BAR-2026-44",
            "bio_public": "GBV legal aid advocate",
            "verification_contact_notes": "Call office ext 204 between 9am-5pm",
        },
    )
    assert apply_resp.status_code == 201
    app_data = apply_resp.json()
    assert app_data["status"] == "pending"

    # Upload encrypted evidence
    ev_resp = await pg_client.post(
        f"/api/v1/verification/applications/{app_data['id']}/evidence",
        headers=app_headers,
        data={"evidence_type": "license_scan"},
        files={"file": ("license.pdf", b"%PDF-1.4-mock-license", "application/pdf")},
    )
    assert ev_resp.status_code == 201
    ev_id = ev_resp.json()["id"]

    # Non-verifier cannot inspect verifier queue or decrypt evidence
    queue_denied = await pg_client.get("/api/v1/verifier/applications", headers=other_headers)
    assert queue_denied.status_code == 403
    assert (
        await pg_client.get(
            f"/api/v1/verifier/applications/{app_data['id']}/evidence/{ev_id}",
            headers=other_headers,
        )
    ).status_code == 403

    # Verifier can download decrypted evidence
    dl_resp = await pg_client.get(
        f"/api/v1/verifier/applications/{app_data['id']}/evidence/{ev_id}",
        headers=ver_headers,
    )
    assert dl_resp.status_code == 200
    assert dl_resp.content == b"%PDF-1.4-mock-license"

    # FR-008: Approving without contact_checked=True and evidence_checked=True must fail
    bad_approve = await pg_client.post(
        f"/api/v1/verifier/applications/{app_data['id']}/review",
        headers=ver_headers,
        json={
            "decision": "approved",
            "contact_checked": False,
            "evidence_checked": True,
        },
    )
    assert bad_approve.status_code == 400

    # Valid human approval
    ok_approve = await pg_client.post(
        f"/api/v1/verifier/applications/{app_data['id']}/review",
        headers=ver_headers,
        json={
            "decision": "approved",
            "contact_checked": True,
            "evidence_checked": True,
            "decision_notes": "Confirmed via phone call and license scan.",
        },
    )
    assert ok_approve.status_code == 200
    assert ok_approve.json()["status"] == "approved"

    # Public profile now shows verified specialty without private PII
    pub = (await pg_client.get(f"/api/v1/profiles/{applicant['public_profile_id']}")).json()
    assert pub["verified_professional_specialty"] == "legal"

    # Seeded dummy Fayda-verified user has flag set and can accept safety pledge
    fayda_login = (
        await pg_client.post(
            "/api/v1/auth/login",
            json={"identifier": "+251911000101", "password": "BuddyDemo!2026"},
        )
    ).json()
    fayda_headers = {"Authorization": f"Bearer {fayda_login['access_token']}"}
    pledge_resp = await pg_client.post("/api/v1/auth/safety-pledge", headers=fayda_headers)
    assert pledge_resp.status_code == 200
    assert "never guarantees" in pledge_resp.json()["notice"]

    fayda_row = (
        await session.execute(select(UserAccount).where(UserAccount.phone == "+251911000101"))
    ).scalar_one()
    assert fayda_row.is_fayda_verified_dummy is True
    assert fayda_row.safety_pledge_accepted_at is not None
    assert fayda_row.phone == "+251911000101"
    from sqlalchemy import text

    raw_enc = (
        await session.execute(
            text("SELECT phone_encrypted, phone_hash FROM user_accounts WHERE id = :uid"),
            {"uid": fayda_row.id},
        )
    ).one()
    assert raw_enc.phone_encrypted and "+251911000101" not in raw_enc.phone_encrypted
    assert raw_enc.phone_hash and len(raw_enc.phone_hash) == 64


async def test_non_enumerating_password_reset_and_step_up_revocation(
    pg_client: AsyncClient,
) -> None:
    from fastapi import FastAPI

    from app.adapters.notifications import NotificationAdapter, NotificationResult
    from app.modules.trusted_contacts.router import get_notification_adapter

    dispatched: list[tuple[str, bool, str]] = []

    class _CapturingNotifier(NotificationAdapter):
        async def send(
            self,
            *,
            recipient: str,
            channel: str,
            message: str,
            discreet: bool = True,
        ) -> NotificationResult:
            dispatched.append((recipient, discreet, message))
            return NotificationResult(
                delivered=True,
                is_simulated=True,
                channel=channel,
                detail="captured",
            )

    test_app: FastAPI = pg_client._transport.app  # type: ignore[attr-defined]
    test_app.dependency_overrides[get_notification_adapter] = lambda: _CapturingNotifier()
    try:
        reg = (
            await pg_client.post(
                "/api/v1/auth/register",
                json={
                    "email": "reset_survivor@example.org",
                    "password": "InitialPassword!2026",
                    "pseudonym_handle": "reset_survivor",
                },
            )
        ).json()
        acc_headers = {"Authorization": f"Bearer {reg['access_token']}"}

        # Request reset for missing vs existing email must return identical 202 payload
        unknown_req = await pg_client.post(
            "/api/v1/auth/password-reset/request",
            json={"identifier": "nobody_here@example.org"},
        )
        known_req = await pg_client.post(
            "/api/v1/auth/password-reset/request",
            json={"identifier": "reset_survivor@example.org"},
        )
        assert unknown_req.status_code == 202
        assert known_req.status_code == 202
        assert unknown_req.json() == known_req.json()
        assert "token" not in known_req.text.lower()

        assert len(dispatched) == 1
        recipient, discreet, msg = dispatched[0]
        assert recipient == "reset_survivor@example.org"
        assert discreet is True
        raw_reset_token = msg.rsplit(": ", 1)[1].strip()

        # Step-up verification rejects wrong password and accepts valid current password
        bad_step_up = await pg_client.post(
            "/api/v1/auth/step-up",
            headers=acc_headers,
            json={"current_password": "WrongPassword!"},
        )
        assert bad_step_up.status_code == 401
        ok_step_up = await pg_client.post(
            "/api/v1/auth/step-up",
            headers=acc_headers,
            json={"current_password": "InitialPassword!2026"},
        )
        assert ok_step_up.status_code == 200
        assert ok_step_up.json()["step_up_token"]

        # Confirming password reset updates password and revokes prior access + refresh tokens
        confirm_res = await pg_client.post(
            "/api/v1/auth/password-reset/confirm",
            json={"token": raw_reset_token, "new_password": "UpdatedPassword!2026"},
        )
        assert confirm_res.status_code == 200
        assert confirm_res.json()["status"] == "password_updated"

        # Single-use reset token cannot be replayed
        replay_reset = await pg_client.post(
            "/api/v1/auth/password-reset/confirm",
            json={"token": raw_reset_token, "new_password": "AnotherPassword!2026"},
        )
        assert replay_reset.status_code == 401

        # Prior access JWT and refresh token are immediately invalid
        assert (await pg_client.get("/api/v1/me/account", headers=acc_headers)).status_code == 401
        assert (
            await pg_client.post(
                "/api/v1/auth/refresh",
                json={"refresh_token": reg["refresh_token"]},
            )
        ).status_code == 401

        # Old password fails; new password logs in cleanly
        assert (
            await pg_client.post(
                "/api/v1/auth/login",
                json={
                    "identifier": "reset_survivor@example.org",
                    "password": "InitialPassword!2026",
                },
            )
        ).status_code == 401
        new_login = await pg_client.post(
            "/api/v1/auth/login",
            json={"identifier": "reset_survivor@example.org", "password": "UpdatedPassword!2026"},
        )
        assert new_login.status_code == 200

        # Invalid evidence magic bytes are rejected at 415
        app_resp = await pg_client.post(
            "/api/v1/verification/apply/professional",
            headers={"Authorization": f"Bearer {new_login.json()['access_token']}"},
            json={
                "specialty": "medical",
                "license_number_ref": "MD-999",
                "bio_public": "Clinic doctor",
                "verification_contact_notes": "Call desk",
            },
        )
        assert app_resp.status_code == 201
        bad_ev = await pg_client.post(
            f"/api/v1/verification/applications/{app_resp.json()['id']}/evidence",
            headers={"Authorization": f"Bearer {new_login.json()['access_token']}"},
            data={"evidence_type": "license_scan"},
            files={"file": ("spoof.pdf", b"<html>not-a-pdf</html>", "application/pdf")},
        )
        assert bad_ev.status_code == 415
    finally:
        test_app.dependency_overrides.pop(get_notification_adapter, None)
