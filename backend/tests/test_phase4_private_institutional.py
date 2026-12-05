"""Phase 4 integration tests: Diary, Trusted Contacts, Institutions, Sessions, Analytics."""

from datetime import UTC, datetime, timedelta

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.diary.models import IncidentDiaryEntry
from app.modules.verification.models import Organization, OrganizationMember
from app.seed import seed_demo_data


async def _register(client: AsyncClient, phone: str, handle: str) -> dict:
    resp = await client.post(
        "/api/v1/auth/register",
        json={"phone": phone, "password": "StrongPassword123!", "pseudonym_handle": handle},
    )
    assert resp.status_code == 201
    return resp.json()


async def test_incident_diary_privacy_encryption_audio_and_export(
    pg_client: AsyncClient,
    pg_db_session: tuple[AsyncSession, object],
) -> None:
    session, _ = pg_db_session
    await seed_demo_data(session)

    owner = await _register(pg_client, "+251944000101", "diary_owner")
    o_headers = {"Authorization": f"Bearer {owner['access_token']}"}

    admin = (
        await pg_client.post(
            "/api/v1/auth/login",
            json={"identifier": "+251900000001", "password": "AdminDemo!2026"},
        )
    ).json()
    admin_headers = {"Authorization": f"Bearer {admin['access_token']}"}

    # Create encrypted diary entry
    created = await pg_client.post(
        "/api/v1/diary/entries",
        headers=o_headers,
        json={
            "title": "Evening confrontation",
            "narrative": "Locked me out of the house and took my phone.",
            "location_text": "Bole, Addis Ababa",
            "tags": ["coercion"],
        },
    )
    assert created.status_code == 201
    entry = created.json()
    entry_id = entry["id"]

    # Raw DB fields are encrypted (FR-182, NFR-003)
    db_row = (await session.execute(select(IncidentDiaryEntry))).scalar_one()
    assert "confrontation" not in db_row.title_encrypted
    assert "Locked me out" not in db_row.narrative_encrypted

    # Admin cannot read another user's diary (FR-182)
    admin_get = await pg_client.get(f"/api/v1/diary/entries/{entry_id}", headers=admin_headers)
    assert admin_get.status_code == 404

    # Edit entry -> appends edit history and updates digest
    edited = await pg_client.patch(
        f"/api/v1/diary/entries/{entry_id}",
        headers=o_headers,
        json={"narrative": "Locked me out and threatened to take my ID."},
    )
    assert edited.status_code == 200
    assert edited.json()["content_sha256"] != entry["content_sha256"]

    # Audio attachment requires incident_diary_audio consent (FR-181)
    no_consent = await pg_client.post(
        f"/api/v1/diary/entries/{entry_id}/audio",
        headers=o_headers,
        files={"file": ("note.ogg", b"OggS-diary-voice", "audio/ogg")},
    )
    assert no_consent.status_code == 403
    assert no_consent.json()["error"]["code"] == "consent_required"

    await pg_client.post(
        "/api/v1/consents",
        headers=o_headers,
        json={"purpose": "incident_diary_audio", "policy_version": "2026-11-v1"},
    )
    with_audio = await pg_client.post(
        f"/api/v1/diary/entries/{entry_id}/audio",
        headers=o_headers,
        files={"file": ("note.ogg", b"OggS-diary-voice", "audio/ogg")},
    )
    assert with_audio.status_code == 200
    assert with_audio.json()["has_audio"] is True

    # Download decrypted audio
    dl = await pg_client.get(f"/api/v1/diary/entries/{entry_id}/audio", headers=o_headers)
    assert dl.status_code == 200
    assert dl.content == b"OggS-diary-voice"

    # Export JSON requires re-auth / step-up token, then includes FR-184 disclaimer & edit history
    denied_exp = await pg_client.get("/api/v1/diary/export", headers=o_headers)
    assert denied_exp.status_code == 401

    step_up = await pg_client.post(
        "/api/v1/auth/step-up",
        headers=o_headers,
        json={"current_password": "StrongPassword123!"},
    )
    assert step_up.status_code == 200
    exp = await pg_client.get(
        "/api/v1/diary/export",
        headers={**o_headers, "X-Step-Up-Token": step_up.json()["step_up_token"]},
    )
    assert exp.status_code == 200
    exp_data = exp.json()
    assert "not represent or guarantee" in exp_data["disclaimer"]
    assert len(exp_data["entries"][0]["edit_history"]) == 2

    # Hard delete removes entry
    assert (
        await pg_client.delete(f"/api/v1/diary/entries/{entry_id}", headers=o_headers)
    ).status_code == 204
    after_del = await pg_client.get(f"/api/v1/diary/entries/{entry_id}", headers=o_headers)
    assert after_del.status_code == 404


async def test_trusted_contacts_consent_simulated_sms_and_revoke(pg_client: AsyncClient) -> None:
    user = await _register(pg_client, "+251944000201", "tc_owner")
    u_headers = {"Authorization": f"Bearer {user['access_token']}"}
    friend = await _register(pg_client, "+251944000202", "tc_friend")
    f_headers = {"Authorization": f"Bearer {friend['access_token']}"}

    # Blocked without trusted_contact_sharing consent
    denied = await pg_client.post(
        "/api/v1/trusted-contacts",
        headers=u_headers,
        json={"display_name": "Sister", "contact_channel": "sms", "phone": "0911778899"},
    )
    assert denied.status_code == 403

    await pg_client.post(
        "/api/v1/consents",
        headers=u_headers,
        json={"purpose": "trusted_contact_sharing", "policy_version": "2026-11-v1"},
    )

    # SMS contact returns simulated confirmation code
    sms_invite = await pg_client.post(
        "/api/v1/trusted-contacts",
        headers=u_headers,
        json={
            "display_name": "Sister Hanna",
            "relationship_label": "sister",
            "contact_channel": "sms",
            "phone": "0911778899",
        },
    )
    assert sms_invite.status_code == 201
    sms_data = sms_invite.json()
    code = sms_data["simulated_confirmation_code"]
    assert code is not None

    bad_confirm = await pg_client.post(
        f"/api/v1/trusted-contacts/{sms_data['id']}/confirm",
        headers=u_headers,
        json={"confirmation_code": "000000"},
    )
    assert bad_confirm.status_code == 400

    ok_confirm = await pg_client.post(
        f"/api/v1/trusted-contacts/{sms_data['id']}/confirm",
        headers=u_headers,
        json={"confirmation_code": code},
    )
    assert ok_confirm.status_code == 200
    assert ok_confirm.json()["status"] == "confirmed"

    # In-app contact must be confirmed by the friend
    in_app = (
        await pg_client.post(
            "/api/v1/trusted-contacts",
            headers=u_headers,
            json={
                "display_name": "Friend",
                "contact_channel": "in_app",
                "target_profile_id": friend["public_profile_id"],
            },
        )
    ).json()
    assert (
        await pg_client.post(f"/api/v1/trusted-contacts/{in_app['id']}/confirm", headers=u_headers)
    ).status_code == 403
    confirmed_app = await pg_client.post(
        f"/api/v1/trusted-contacts/{in_app['id']}/confirm",
        headers=f_headers,
    )
    assert confirmed_app.status_code == 200
    assert confirmed_app.json()["status"] == "confirmed"

    # Revoke access immediately (FR-202)
    revoked = await pg_client.post(
        f"/api/v1/trusted-contacts/{sms_data['id']}/revoke",
        headers=u_headers,
    )
    assert revoked.status_code == 200
    assert revoked.json()["status"] == "revoked"


async def test_institutional_isolation_private_reviews_and_admin_escalation(
    pg_client: AsyncClient,
    pg_db_session: tuple[AsyncSession, object],
) -> None:
    session, _ = pg_db_session
    await seed_demo_data(session)

    org = (
        await session.execute(
            select(Organization).where(Organization.name == "Demo Addis One-Stop Centre")
        )
    ).scalar_one()

    org_admin = await _register(pg_client, "+251944000301", "org_admin_1")
    oa_headers = {"Authorization": f"Bearer {org_admin['access_token']}"}
    outsider = await _register(pg_client, "+251944000302", "outsider_1")
    out_headers = {"Authorization": f"Bearer {outsider['access_token']}"}

    session.add(
        OrganizationMember(
            organization_id=org.id,
            user_id=org_admin["user_id"],
            org_role="org_admin",
        )
    )
    await session.commit()

    # Outsider submits an assistance request & a private anonymous review
    await pg_client.post(
        f"/api/v1/directory/organizations/{org.id}/request-assistance",
        headers=out_headers,
        json={"contact_info": "+251911009988", "note": "Help"},
    )
    rev = await pg_client.post(
        f"/api/v1/directory/organizations/{org.id}/reviews",
        headers=out_headers,
        json={
            "service_quality_score": 4,
            "accessibility_score": 2,
            "missing_services": ["sign_language_interpreter"],
            "accessibility_issues": ["no_ramp"],
            "comment": "Staff was kind, but entrance ramp was missing.",
            "escalate_to_admin": True,
        },
    )
    assert rev.status_code == 201
    assert "never published publicly" in rev.json()["privacy_warning"]

    # Outsider cannot read institution dashboard (FR-221)
    assert (
        await pg_client.get(f"/api/v1/institution/{org.id}/requests", headers=out_headers)
    ).status_code == 403

    # Org admin reads requests & reviews without seeing reviewer identity
    reqs = (
        await pg_client.get(f"/api/v1/institution/{org.id}/requests", headers=oa_headers)
    ).json()
    assert len(reqs) == 1
    assert reqs[0]["note"] == "Help"

    reviews = (
        await pg_client.get(f"/api/v1/institution/{org.id}/reviews", headers=oa_headers)
    ).json()
    assert len(reviews) == 1
    assert "user_id" not in reviews[0]

    # Public org profile never leaks private reviews (FR-241)
    pub_org = (await pg_client.get(f"/api/v1/directory/organizations/{org.id}")).json()
    assert "reviews" not in pub_org

    # Admin inspects escalated reviews
    admin = (
        await pg_client.post(
            "/api/v1/auth/login",
            json={"identifier": "+251900000001", "password": "AdminDemo!2026"},
        )
    ).json()
    esc = await pg_client.get(
        "/api/v1/admin/reviews/escalated",
        headers={"Authorization": f"Bearer {admin['access_token']}"},
    )
    assert esc.status_code == 200
    assert len(esc.json()) == 1


async def test_group_sessions_invitee_gated_url_and_policymaker_k_anonymity(
    pg_client: AsyncClient,
    pg_db_session: tuple[AsyncSession, object],
) -> None:
    session, _ = pg_db_session
    await seed_demo_data(session)

    verifier = (
        await pg_client.post(
            "/api/v1/auth/login",
            json={"identifier": "+251900000002", "password": "VerifierDemo!2026"},
        )
    ).json()
    ver_headers = {"Authorization": f"Bearer {verifier['access_token']}"}

    # Verify a professional host
    host = await _register(pg_client, "+251944000401", "group_host")
    h_headers = {"Authorization": f"Bearer {host['access_token']}"}
    app = (
        await pg_client.post(
            "/api/v1/verification/apply/professional",
            headers=h_headers,
            json={"specialty": "social_work", "verification_contact_notes": "Office"},
        )
    ).json()
    await pg_client.post(
        f"/api/v1/verifier/applications/{app['id']}/review",
        headers=ver_headers,
        json={"decision": "approved", "contact_checked": True, "evidence_checked": True},
    )
    host_login = (
        await pg_client.post(
            "/api/v1/auth/login",
            json={"identifier": "+251944000401", "password": "StrongPassword123!"},
        )
    ).json()
    h_headers = {"Authorization": f"Bearer {host_login['access_token']}"}

    created = await pg_client.post(
        "/api/v1/sessions",
        headers=h_headers,
        json={
            "title_i18n": {"en": "Weekly Peer Healing Circle"},
            "scheduled_at": (datetime.now(UTC) + timedelta(days=2)).isoformat(),
            "meeting_url": "https://meet.google.com/abc-defg-hij",
            "eligibility_policy": "open_registered",
        },
    )
    assert created.status_code == 201
    session_id = created.json()["id"]

    # List endpoint omits meeting_url (FR-132)
    listing = (await pg_client.get("/api/v1/sessions")).json()
    assert "meeting_url" not in listing[0]

    # Non-registered user sees meeting_url=None on detail
    member = await _register(pg_client, "+251944000402", "session_member")
    m_headers = {"Authorization": f"Bearer {member['access_token']}"}
    detail_before = (
        await pg_client.get(f"/api/v1/sessions/{session_id}", headers=m_headers)
    ).json()
    assert detail_before["meeting_url"] is None

    # After registering, participant receives decrypted meeting_url
    assert (
        await pg_client.post(f"/api/v1/sessions/{session_id}/register", headers=m_headers)
    ).status_code == 200
    detail_after = (await pg_client.get(f"/api/v1/sessions/{session_id}", headers=m_headers)).json()
    assert detail_after["meeting_url"] == "https://meet.google.com/abc-defg-hij"

    # Policymaker analytics: non-policymaker rejected, small buckets (<5) suppressed (FR-142)
    assert (await pg_client.get("/api/v1/analytics/summary", headers=m_headers)).status_code == 403

    org = (
        await session.execute(
            select(Organization).where(Organization.name == "Demo Addis One-Stop Centre")
        )
    ).scalar_one()
    # Submit 5 reviews with tag "shelter_bed" (>= k=5) and 2 with "childcare" (< k=5)
    for i in range(5):
        missing = ["shelter_bed", "childcare"] if i < 2 else ["shelter_bed"]
        await pg_client.post(
            f"/api/v1/directory/organizations/{org.id}/reviews",
            headers=m_headers,
            json={
                "service_quality_score": 4,
                "accessibility_score": 4,
                "missing_services": missing,
            },
        )

    policy = (
        await pg_client.post(
            "/api/v1/auth/login",
            json={"identifier": "+251900000004", "password": "PolicyDemo!2026"},
        )
    ).json()
    stats = await pg_client.get(
        "/api/v1/analytics/summary",
        headers={"Authorization": f"Bearer {policy['access_token']}"},
    )
    assert stats.status_code == 200
    data = stats.json()
    assert data["suppression_threshold"] == 5
    missing_map = {b["label"]: b for b in data["reported_missing_services"]}
    assert missing_map["shelter_bed"] == {"label": "shelter_bed", "count": 5, "suppressed": False}
    assert missing_map["childcare"] == {"label": "childcare", "count": None, "suppressed": True}


async def test_institution_profile_update_register_professional_and_self_setup(
    pg_client: AsyncClient,
    pg_db_session: tuple[AsyncSession, object],
) -> None:
    session, _ = pg_db_session
    await seed_demo_data(session)

    # Sign in as seeded org_admin for Demo Addis One-Stop Centre
    inst_login = (
        await pg_client.post(
            "/api/v1/auth/login",
            json={"identifier": "intake.addis.osc@bruhenat.local", "password": "OrgDemo!2026"},
        )
    ).json()
    inst_headers = {"Authorization": f"Bearer {inst_login['access_token']}"}
    orgs = (await pg_client.get("/api/v1/institution/me", headers=inst_headers)).json()
    org_id = orgs[0]["organization_id"]

    # Update organization profile
    updated_org = await pg_client.patch(
        f"/api/v1/institution/{org_id}/profile",
        headers=inst_headers,
        json={
            "description_en": "Updated 24/7 integrated support centre.",
            "allows_assistance_requests": True,
            "services_offered": ["medical", "legal", "psychosocial"],
        },
    )
    assert updated_org.status_code == 200
    assert updated_org.json()["description"]["text"] == "Updated 24/7 integrated support centre."

    # Institution registers a professional tied to this organization
    created_pro = await pg_client.post(
        f"/api/v1/institution/{org_id}/professionals",
        headers=inst_headers,
        json={
            "email": "pro.tied@example.org",
            "password": "ProStrongPass!2026",
            "display_name": "Dr. Meron Tadesse",
            "specialty": "legal",
            "license_number_ref": "ET-BAR-991",
            "languages": ["Amharic", "English"],
        },
    )
    assert created_pro.status_code == 201
    pro_data = created_pro.json()
    assert pro_data["organization_id"] == org_id
    assert pro_data["verification_status"] == "approved"

    roster = (
        await pg_client.get(f"/api/v1/institution/{org_id}/professionals", headers=inst_headers)
    ).json()
    assert any(p["email"] == "pro.tied@example.org" for p in roster)

    # Professional signs in (no separate signup), updates profile, publishes a guide
    pro_login = (
        await pg_client.post(
            "/api/v1/auth/login",
            json={"identifier": "pro.tied@example.org", "password": "ProStrongPass!2026"},
        )
    ).json()
    pro_headers = {"Authorization": f"Bearer {pro_login['access_token']}"}
    assert "verified_professional" in pro_login["roles"]

    me_pro = await pg_client.get("/api/v1/institution/professional/me", headers=pro_headers)
    assert me_pro.status_code == 200
    assert me_pro.json()["organization_name"] == "Demo Addis One-Stop Centre"

    patched_pro = await pg_client.patch(
        "/api/v1/institution/professional/me",
        headers=pro_headers,
        json={"location_text": "Kirkos Legal Room 12", "bio_public": "Updated legal bio."},
    )
    assert patched_pro.status_code == 200
    assert patched_pro.json()["location_text"] == "Kirkos Legal Room 12"

    edu = await pg_client.post(
        "/api/v1/educational",
        headers=pro_headers,
        json={
            "media_type": "guide",
            "title_i18n": {"en": "Legal Aid Steps"},
            "summary_i18n": {"en": "How legal aid intake works."},
            "body_i18n": {"en": "Step-by-step confidential intake guidance."},
            "tags": ["life"],
        },
    )
    assert edu.status_code == 201
    my_edus = (await pg_client.get("/api/v1/educational/mine", headers=pro_headers)).json()
    assert len(my_edus) == 1
    assert my_edus[0]["status"] == "pending_review"

    # Institution submits a resource guide and checks /resources/mine
    res_sub = await pg_client.post(
        "/api/v1/resources",
        headers=inst_headers,
        json={
            "category": "legal",
            "title_i18n": {"en": "Centre Intake Guide"},
            "summary_i18n": {"en": "What to bring or expect."},
            "body_i18n": {"en": "Full confidential intake guide."},
            "source_provenance": "Demo Addis One-Stop Centre",
        },
    )
    assert res_sub.status_code == 201
    my_res = (await pg_client.get("/api/v1/resources/mine", headers=inst_headers)).json()
    assert len(my_res) == 1
    assert my_res[0]["status"] == "pending_review"


async def test_policymaker_extended_analytics_and_secondary_suppression(
    pg_client: AsyncClient,
    pg_db_session: tuple[AsyncSession, object],
) -> None:
    session, _ = pg_db_session
    await seed_demo_data(session)

    # Record a guest session visit (non-identifying)
    guest_res = await pg_client.post("/api/v1/auth/guest", json={"preferred_lang": "am"})
    assert guest_res.status_code == 200

    # Register a user who submits 5 assistance requests (legal_aid >= k=5) and 2 (safe_shelter < 5)
    user = await _register(pg_client, "+251955000501", "policy_user_probe")
    u_headers = {"Authorization": f"Bearer {user['access_token']}"}
    org = (
        await session.execute(
            select(Organization).where(Organization.name == "Demo Addis One-Stop Centre")
        )
    ).scalar_one()

    for _ in range(5):
        r = await pg_client.post(
            f"/api/v1/directory/organizations/{org.id}/request-assistance",
            headers=u_headers,
            json={"help_category": "legal_aid", "note": "Need legal support"},
        )
        assert r.status_code == 201
    for _ in range(2):
        r = await pg_client.post(
            f"/api/v1/directory/organizations/{org.id}/request-assistance",
            headers=u_headers,
            json={"help_category": "safe_shelter"},
        )
        assert r.status_code == 201

    # Enable nearby SOS consent briefly or pass region-free + regional triggers:
    # 5 SOS in Addis Ababa and 1 Duress in Addis Ababa -> total=6 (>=5), but duress=1 (<5)
    # so secondary disclosure control must suppress sub-counts while keeping total=6.
    for _ in range(5):
        sos = await pg_client.post(
            "/api/v1/safety/sos",
            headers=u_headers,
            json={"trigger_method": "button", "region": "Addis Ababa"},
        )
        assert sos.status_code == 201
    duress = await pg_client.post(
        "/api/v1/safety/duress",
        headers=u_headers,
        json={"trigger_method": "shake", "region": "Addis Ababa"},
    )
    assert duress.status_code == 201

    policy_login = (
        await pg_client.post(
            "/api/v1/auth/login",
            json={"identifier": "+251900000004", "password": "PolicyDemo!2026"},
        )
    ).json()
    p_headers = {"Authorization": f"Bearer {policy_login['access_token']}"}

    stats_res = await pg_client.get("/api/v1/analytics/summary?period=30d", headers=p_headers)
    assert stats_res.status_code == 200
    body = stats_res.json()
    assert body["period"] == "30d"
    assert body["platform_overview"]["total_registered_users"] >= 2
    assert body["platform_overview"]["guest_sessions_issued"] >= 1
    assert body["platform_overview"]["actively_engaged_users_30d"] >= 1
    assert body["platform_overview"]["total_assistance_requests"] == 7
    assert body["platform_overview"]["total_sos_events"] == 5
    assert body["platform_overview"]["total_duress_events"] == 1

    cat_map = {b["label"]: b for b in body["requests_by_help_category"]}
    assert cat_map["legal_aid"] == {"label": "legal_aid", "count": 5, "suppressed": False}
    assert cat_map["safe_shelter"] == {"label": "safe_shelter", "count": None, "suppressed": True}

    reg_safety = {b["region"]: b for b in body["safety_by_region"]}
    assert reg_safety["Addis Ababa"]["total_count"] == 6
    assert reg_safety["Addis Ababa"]["suppressed"] is True
    assert reg_safety["Addis Ababa"]["sos_count"] is None
    assert reg_safety["Addis Ababa"]["duress_count"] is None


