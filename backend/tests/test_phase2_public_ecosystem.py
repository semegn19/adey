"""Phase 2 integration tests: Directory, Resources, Self-Care, Self-Assessment, i18n."""

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.directory.models import AssistanceRequest
from app.modules.self_care.models import SelfAssessmentRecord
from app.modules.verification.models import Organization
from app.seed import seed_demo_data


async def test_directory_hides_unapproved_listings_and_supports_stateless_geo(
    pg_client: AsyncClient,
    pg_db_session: tuple[AsyncSession, object],
) -> None:
    session, _ = pg_db_session
    await seed_demo_data(session)

    # Public guest sees only approved listings, NOT the pending Adama listing
    pub_resp = await pg_client.get("/api/v1/directory/listings", params={"limit": 100})
    assert pub_resp.status_code == 200
    listings = pub_resp.json()
    assert len(listings) >= 1
    assert all(item["verification_status"] == "approved" for item in listings)
    assert not any("Demo Adama Legal Aid Desk" in item["name"]["text"] for item in listings)

    # Stateless lat/lng sorting works without auth or consent
    geo_resp = await pg_client.get(
        "/api/v1/directory/listings",
        params={"lat": 9.01, "lng": 38.76, "radius_km": 20},
    )
    assert geo_resp.status_code == 200
    assert geo_resp.json()[0]["distance_km"] is not None

    # Register user and submit a new listing (starts pending and hidden)
    user = (
        await pg_client.post(
            "/api/v1/auth/register",
            json={"phone": "+251922000101", "password": "StrongPassword123!"},
        )
    ).json()
    user_headers = {"Authorization": f"Bearer {user['access_token']}"}

    submit_resp = await pg_client.post(
        "/api/v1/directory/listings/submit",
        headers=user_headers,
        json={
            "name_i18n": {"en": "Hawassa Support Desk", "am": "የሀዋሳ የድጋፍ ማዕከል"},
            "category": "one_stop_centre",
            "region": "Sidama",
            "lat": 7.05,
            "lng": 38.47,
            "source_provenance": "Community submission",
        },
    )
    assert submit_resp.status_code == 201
    new_id = submit_resp.json()["id"]

    # Hidden until human verifier approves
    assert (await pg_client.get(f"/api/v1/directory/listings/{new_id}")).status_code == 404

    verifier = (
        await pg_client.post(
            "/api/v1/auth/login",
            json={"identifier": "+251900000002", "password": "VerifierDemo!2026"},
        )
    ).json()
    ver_headers = {"Authorization": f"Bearer {verifier['access_token']}"}

    # FR-026: Cannot mark unapproved listing as availability_verified
    bad_rev = await pg_client.post(
        f"/api/v1/verifier/listings/{new_id}/review",
        headers=ver_headers,
        json={
            "verification_status": "pending",
            "accepts_referrals": False,
            "availability_verified": True,
        },
    )
    assert bad_rev.status_code == 400

    ok_rev = await pg_client.post(
        f"/api/v1/verifier/listings/{new_id}/review",
        headers=ver_headers,
        json={
            "verification_status": "approved",
            "accepts_referrals": True,
            "availability_verified": True,
        },
    )
    assert ok_rev.status_code == 200
    assert ok_rev.json()["availability_verified"] is True

    # Now visible publicly in Sidama region
    sidama = await pg_client.get("/api/v1/directory/listings", params={"region": "Sidama"})
    assert sidama.status_code == 200
    assert any(item["id"] == new_id for item in sidama.json())


async def test_assistance_request_allows_guests_and_encrypts_note(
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

    # Unauthenticated anonymous/guest visitor can submit assistance request
    req_resp = await pg_client.post(
        f"/api/v1/directory/organizations/{org.id}/request-assistance",
        json={
            "contact_info": "+251911998877",
            "note": "Need private legal consultation tomorrow morning.",
        },
    )
    assert req_resp.status_code == 201
    assert req_resp.json()["requester_type"] == "anonymous"

    # Stored note is encrypted at rest
    stored = (await session.execute(select(AssistanceRequest))).scalar_one()
    assert stored.note_encrypted is not None
    assert "consultation" not in stored.note_encrypted
    assert stored.contact_info_encrypted is not None
    assert "998877" not in stored.contact_info_encrypted


async def test_resources_human_gate_withdrawal_and_multilingual_warning(
    pg_client: AsyncClient,
    pg_db_session: tuple[AsyncSession, object],
) -> None:
    session, _ = pg_db_session
    await seed_demo_data(session)

    # Only published resources appear; draft hidden
    res_list = (
        await pg_client.get("/api/v1/resources", params={"lang": "am", "limit": 50})
    ).json()
    assert len(res_list) >= 1
    assert not any("Unreviewed Draft Legal Note" in item["title"]["text"] for item in res_list)
    demo_res = next(
        item
        for item in res_list
        if "የሙከራ" in item["title"]["text"] or "Demo National Support" in item["title"]["text"]
    )
    # Amharic title exists as draft (safety_sensitive=True -> FR-251 review_warning set)
    assert demo_res["title"]["resolved_lang"] == "am"
    assert demo_res["title"]["translation_reviewed"] is False
    assert demo_res["title"]["review_warning"] is not None
    # Summary falls back to English
    assert demo_res["summary"]["is_fallback"] is True
    assert demo_res["summary"]["resolved_lang"] == "en"

    # User submits researched resource -> enters pending_review
    user = (
        await pg_client.post(
            "/api/v1/auth/register",
            json={"phone": "+251922000202", "password": "StrongPassword123!"},
        )
    ).json()
    u_headers = {"Authorization": f"Bearer {user['access_token']}"}
    created = await pg_client.post(
        "/api/v1/resources",
        headers=u_headers,
        json={
            "category": "legal",
            "title_i18n": {"en": "Ethiopian Family Law Overview"},
            "summary_i18n": {"en": "Key legal protections."},
            "body_i18n": {"en": "Detailed verified legal steps."},
            "translation_review_status": {"en": "human_reviewed"},
            "source_provenance": "Ministry Justice Portal",
            "source_type": "researched",
        },
    )
    assert created.status_code == 201
    res_id = created.json()["id"]
    assert created.json()["status"] == "pending_review"
    assert (await pg_client.get(f"/api/v1/resources/{res_id}")).status_code == 404

    verifier = (
        await pg_client.post(
            "/api/v1/auth/login",
            json={"identifier": "+251900000002", "password": "VerifierDemo!2026"},
        )
    ).json()
    v_headers = {"Authorization": f"Bearer {verifier['access_token']}"}

    # Approve -> becomes visible
    approved = await pg_client.post(
        f"/api/v1/verifier/resources/{res_id}/review",
        headers=v_headers,
        json={"decision": "approved", "notes": "Checked legal citations."},
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "published"
    assert (await pg_client.get(f"/api/v1/resources/{res_id}")).status_code == 200

    # Withdraw -> hidden again (FR-033)
    withdrawn = await pg_client.post(
        f"/api/v1/verifier/resources/{res_id}/review",
        headers=v_headers,
        json={"decision": "withdrawn", "notes": "Outdated statute."},
    )
    assert withdrawn.status_code == 200
    assert (await pg_client.get(f"/api/v1/resources/{res_id}")).status_code == 404


async def test_self_care_and_consent_gated_self_assessment(
    pg_client: AsyncClient,
    pg_db_session: tuple[AsyncSession, object],
) -> None:
    session, _ = pg_db_session
    await seed_demo_data(session)

    # Self-care feed works without auth
    feed = await pg_client.get("/api/v1/self-care/feed")
    assert feed.status_code == 200
    assert len(feed.json()) == 2

    # Template returns FR-161 disclaimer
    tpl = await pg_client.get("/api/v1/self-assessment/current")
    assert tpl.status_code == 200
    assert "not a medical" in tpl.json()["disclaimer"]["text"].lower()

    # Stateless evaluation works without auth and writes 0 DB rows
    eval_resp = await pg_client.post(
        "/api/v1/self-assessment/evaluate",
        json={
            "answers": [
                {"question_id": "q1_isolation", "frequency": "often"},
                {"question_id": "q2_fear", "frequency": "often"},
            ],
            "save": False,
        },
    )
    assert eval_resp.status_code == 200
    assert eval_resp.json()["saved"] is False
    assert eval_resp.json()["reflection_band"] == "elevated"
    assert (await session.execute(select(SelfAssessmentRecord))).scalars().all() == []

    # Guest token trying save=true without consent gets 403 consent_required
    guest = (await pg_client.post("/api/v1/auth/guest", json={"preferred_lang": "en"})).json()
    g_headers = {"Authorization": f"Bearer {guest['guest_token']}"}
    no_consent = await pg_client.post(
        "/api/v1/self-assessment/evaluate",
        headers=g_headers,
        json={
            "answers": [{"question_id": "q1_isolation", "frequency": "sometimes"}],
            "save": True,
        },
    )
    assert no_consent.status_code == 403
    assert no_consent.json()["error"]["code"] == "consent_required"

    # Grant self_assessment_save consent -> save succeeds & can be deleted
    await pg_client.post(
        "/api/v1/consents",
        headers=g_headers,
        json={"purpose": "self_assessment_save", "policy_version": "2026-11-v1"},
    )
    saved_resp = await pg_client.post(
        "/api/v1/self-assessment/evaluate",
        headers=g_headers,
        json={
            "answers": [{"question_id": "q1_isolation", "frequency": "sometimes"}],
            "save": True,
        },
    )
    assert saved_resp.status_code == 200
    assert saved_resp.json()["saved"] is True
    record_id = saved_resp.json()["saved_record_id"]

    history = (await pg_client.get("/api/v1/self-assessment/history", headers=g_headers)).json()
    assert len(history) == 1

    del_resp = await pg_client.delete(
        f"/api/v1/self-assessment/history/{record_id}",
        headers=g_headers,
    )
    assert del_resp.status_code == 204


async def test_self_assessment_v2_domains_critical_override_and_skipped(
    pg_client: AsyncClient,
    pg_db_session: tuple[AsyncSession, object],
) -> None:
    session, _ = pg_db_session
    await seed_demo_data(session)

    # v2.0 template exposes 12 localized questions and domain metadata
    tpl = (await pg_client.get("/api/v1/self-assessment/current?lang=am")).json()
    assert tpl["version"] == "v2.0"
    assert len(tpl["questions"]) == 12
    assert tpl["questions"][0]["prompt"]["resolved_lang"] == "am"
    assert any(q["quick_checkin"] for q in tpl["questions"])

    # Skipped answers do not inflate score; digital "often" flags digital domain & digital_safety rec
    digital_resp = await pg_client.post(
        "/api/v1/self-assessment/evaluate?lang=en",
        json={
            "answers": [
                {"question_id": "q4_belittling", "frequency": "skipped"},
                {"question_id": "q7_digital", "frequency": "often"},
                {"question_id": "q12_support_network", "frequency": "never"},
            ],
            "save": False,
        },
    )
    assert digital_resp.status_code == 200
    digital_data = digital_resp.json()
    assert digital_data["reflection_band"] == "moderate"
    assert digital_data["critical_trigger"] is False
    assert "digital" in digital_data["flagged_domains"]
    assert digital_data["has_support_network"] is False
    rec_keys = [r["key"] for r in digital_data["recommendations"]]
    assert "digital_safety" in rec_keys
    assert "community_circles" in rec_keys

    # Critical safety trigger: even one "sometimes" on q11_physical elevates immediately
    guest = (await pg_client.post("/api/v1/auth/guest", json={"preferred_lang": "en"})).json()
    g_headers = {"Authorization": f"Bearer {guest['guest_token']}"}
    await pg_client.post(
        "/api/v1/consents",
        headers=g_headers,
        json={"purpose": "self_assessment_save", "policy_version": "2026-11-v1"},
    )
    crit_resp = await pg_client.post(
        "/api/v1/self-assessment/evaluate",
        headers=g_headers,
        json={
            "answers": [
                {"question_id": "q11_physical", "frequency": "sometimes"},
                {"question_id": "q1_isolation", "frequency": "never"},
            ],
            "context_relation": "family",
            "save": True,
        },
    )
    assert crit_resp.status_code == 200
    crit_data = crit_resp.json()
    assert crit_data["reflection_band"] == "elevated"
    assert crit_data["critical_trigger"] is True
    assert any(r["key"] == "safety_plan" for r in crit_data["recommendations"])

    history = (await pg_client.get("/api/v1/self-assessment/history", headers=g_headers)).json()
    assert len(history) == 1
    assert history[0]["template_version"] == "v2.0"
    assert history[0]["reflection_band"] == "elevated"
    assert len(history[0]["answers"]) == 2


async def test_public_consultation_professionals_and_direct_chat(
    pg_client: AsyncClient,
    pg_db_session: tuple[AsyncSession, object],
) -> None:
    session, _ = pg_db_session
    await seed_demo_data(session)

    all_pros = (await pg_client.get("/api/v1/directory/professionals")).json()
    assert len(all_pros) >= 9

    tfgbv_pros = (
        await pg_client.get(
            "/api/v1/directory/professionals",
            params={"specialty": "tfgbv_advisor"},
        )
    ).json()
    assert len(tfgbv_pros) == 1
    sara = tfgbv_pros[0]
    assert sara["display_name"] == "Sara Mohammed"
    assert sara["photo_url"] == "/professionals/sara.svg"
    assert sara["public_contact"]
    assert sara["location_text"]
    assert sara["bio_public"]

    profile_resp = await pg_client.get(f"/api/v1/directory/professionals/{sara['id']}")
    assert profile_resp.status_code == 200
    assert profile_resp.json()["profile_id"] == sara["profile_id"]

    reg = await pg_client.post(
        "/api/v1/auth/register",
        json={
            "phone": "+251955009911",
            "password": "StrongPassword123!",
            "pseudonym_handle": "consult_user_1",
        },
    )
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    conv = (
        await pg_client.post(
            "/api/v1/conversations",
            headers=headers,
            json={"target_profile_id": sara["profile_id"]},
        )
    ).json()
    assert conv["conversation_type"] == "user_to_professional"
    assert conv["status"] == "active"
    assert conv["peer"]["display_name"] == "Sara Mohammed"
    assert conv["peer"]["photo_url"] == "/professionals/sara.svg"

    msg_resp = await pg_client.post(
        f"/api/v1/conversations/{conv['id']}/messages",
        headers=headers,
        json={"body": "Hello Sara, I need advice about online harassment."},
    )
    assert msg_resp.status_code == 201
    assert msg_resp.json()["body"] == "Hello Sara, I need advice about online harassment."


async def test_public_organizations_directory_and_support_chat(
    pg_client: AsyncClient,
    pg_db_session: tuple[AsyncSession, object],
) -> None:
    session, _ = pg_db_session
    await seed_demo_data(session)

    orgs_resp = await pg_client.get("/api/v1/directory/organizations")
    assert orgs_resp.status_code == 200
    orgs = orgs_resp.json()
    assert len(orgs) >= 6
    assert any(o["name"] == "Demo Addis One-Stop Centre" for o in orgs)

    legal_orgs = (
        await pg_client.get("/api/v1/directory/organizations", params={"org_type": "legal_aid"})
    ).json()
    assert len(legal_orgs) >= 1
    org = legal_orgs[0]
    assert org["allows_assistance_requests"] is True

    detail = (await pg_client.get(f"/api/v1/directory/organizations/{org['id']}")).json()
    assert detail["name"] == org["name"]
    assert detail["public_contact_info"]["phone"]

    reg = await pg_client.post(
        "/api/v1/auth/register",
        json={
            "phone": "+251955008822",
            "password": "StrongPassword123!",
            "pseudonym_handle": "org_requester_1",
        },
    )
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    conv_resp = await pg_client.post(
        "/api/v1/conversations",
        headers=headers,
        json={"organization_id": org["id"]},
    )
    assert conv_resp.status_code == 201
    conv = conv_resp.json()
    assert conv["conversation_type"] == "user_to_organization"
    assert conv["status"] == "active"
    assert conv["organization_id"] == org["id"]
    assert conv["organization_name"] == org["name"]

    msg_resp = await pg_client.post(
        f"/api/v1/conversations/{conv['id']}/messages",
        headers=headers,
        json={"body": "I need legal advice on protection orders."},
    )
    assert msg_resp.status_code == 201

    my_reqs = (
        await pg_client.get("/api/v1/directory/assistance-requests/me", headers=headers)
    ).json()
    assert any(r["organization_id"] == org["id"] for r in my_reqs)
