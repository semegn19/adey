"""Phase 5 integration tests: Live Location, SOS/Duress PIN, Walking Buddy, Voice."""

from datetime import UTC, datetime, timedelta

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.seed import seed_demo_data


async def _register(client: AsyncClient, phone: str, handle: str) -> dict:
    resp = await client.post(
        "/api/v1/auth/register",
        json={"phone": phone, "password": "StrongPassword123!", "pseudonym_handle": handle},
    )
    assert resp.status_code == 201
    return resp.json()


async def _add_confirmed_sms_contact(
    client: AsyncClient,
    headers: dict[str, str],
    phone: str = "0911889900",
) -> str:
    await client.post(
        "/api/v1/consents",
        headers=headers,
        json={"purpose": "trusted_contact_sharing", "policy_version": "2026-11-v1"},
    )
    inv = (
        await client.post(
            "/api/v1/trusted-contacts",
            headers=headers,
            json={"display_name": "Emergency Sis", "contact_channel": "sms", "phone": phone},
        )
    ).json()
    await client.post(
        f"/api/v1/trusted-contacts/{inv['id']}/confirm",
        headers=headers,
        json={"confirmation_code": inv["simulated_confirmation_code"]},
    )
    return inv["id"]


async def test_live_location_sharing_consent_recipients_and_stop(pg_client: AsyncClient) -> None:
    owner = await _register(pg_client, "+251955000101", "loc_owner")
    o_headers = {"Authorization": f"Bearer {owner['access_token']}"}
    friend = await _register(pg_client, "+251955000102", "loc_friend")
    f_headers = {"Authorization": f"Bearer {friend['access_token']}"}
    stranger = await _register(pg_client, "+251955000103", "loc_stranger")
    s_headers = {"Authorization": f"Bearer {stranger['access_token']}"}

    # Blocked without live_location_sharing consent (FR-120)
    denied = await pg_client.post(
        "/api/v1/location-shares",
        headers=o_headers,
        json={
            "purpose": "trusted_contact",
            "duration_minutes": 30,
            "recipient_profile_ids": [friend["public_profile_id"]],
        },
    )
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "consent_required"

    await pg_client.post(
        "/api/v1/consents",
        headers=o_headers,
        json={"purpose": "live_location_sharing", "policy_version": "2026-11-v1"},
    )
    share = (
        await pg_client.post(
            "/api/v1/location-shares",
            headers=o_headers,
            json={
                "purpose": "trusted_contact",
                "duration_minutes": 30,
                "recipient_profile_ids": [friend["public_profile_id"]],
            },
        )
    ).json()
    share_id = share["id"]

    # Owner pings coordinates; recipient sees update; stranger blocked (FR-124)
    ping = await pg_client.post(
        f"/api/v1/location-shares/{share_id}/ping",
        headers=o_headers,
        json={"lat": 9.01, "lng": 38.75},
    )
    assert ping.status_code == 200
    assert ping.json()["is_stale"] is False

    friend_view = await pg_client.get(f"/api/v1/location-shares/{share_id}", headers=f_headers)
    assert friend_view.status_code == 200
    assert friend_view.json()["last_lat"] == 9.01

    assert (
        await pg_client.get(f"/api/v1/location-shares/{share_id}", headers=s_headers)
    ).status_code == 403

    # Stop immediately terminates recipient access (FR-123)
    stopped = await pg_client.post(f"/api/v1/location-shares/{share_id}/stop", headers=o_headers)
    assert stopped.status_code == 200
    assert stopped.json()["status"] == "stopped"
    assert (
        await pg_client.get(f"/api/v1/location-shares/{share_id}", headers=f_headers)
    ).status_code == 403


async def test_sos_duress_pin_acknowledgement_and_audio_consent(pg_client: AsyncClient) -> None:
    user = await _register(pg_client, "+251955000201", "sos_user")
    u_headers = {"Authorization": f"Bearer {user['access_token']}"}
    contact = await _register(pg_client, "+251955000202", "sos_contact")
    c_headers = {"Authorization": f"Bearer {contact['access_token']}"}

    # Add confirmed in-app trusted contact
    await pg_client.post(
        "/api/v1/consents",
        headers=u_headers,
        json={"purpose": "trusted_contact_sharing", "policy_version": "2026-11-v1"},
    )
    inv = (
        await pg_client.post(
            "/api/v1/trusted-contacts",
            headers=u_headers,
            json={
                "display_name": "Trusted Friend",
                "contact_channel": "in_app",
                "target_profile_id": contact["public_profile_id"],
            },
        )
    ).json()
    await pg_client.post(f"/api/v1/trusted-contacts/{inv['id']}/confirm", headers=c_headers)

    # Trigger SOS -> helpline simulated + in_app trusted contact delivered
    sos = await pg_client.post(
        "/api/v1/safety/sos",
        headers=u_headers,
        json={"trigger_method": "button", "note": "Need urgent help"},
    )
    assert sos.status_code == 201
    sos_data = sos.json()
    assert sos_data["status"] == "delivered"
    assert "No live police" in sos_data["honest_status_notice"]
    assert any(d["is_simulated"] is True for d in sos_data["deliveries"])

    # Repeat-ping creates additional delivery rows;
    # in-app contact acknowledgement handles multiple rows (FR-105, FR-107)
    rep_ping = await pg_client.post(
        f"/api/v1/safety/events/{sos_data['id']}/repeat-ping",
        headers=u_headers,
    )
    assert rep_ping.status_code == 200

    # Trusted contact can view incoming active alert
    incoming = await pg_client.get("/api/v1/safety/incoming", headers=c_headers)
    assert incoming.status_code == 200
    assert any(item["safety_event_id"] == sos_data["id"] for item in incoming.json())

    # In-app trusted contact acknowledges receipt (FR-105)
    ack = await pg_client.post(
        f"/api/v1/safety/events/{sos_data['id']}/acknowledge",
        headers=c_headers,
    )
    assert ack.status_code == 200
    assert ack.json()["status"] == "acknowledged"

    # Audio requires sos_audio_recording consent (FR-108)
    no_audio = await pg_client.post(
        f"/api/v1/safety/events/{sos_data['id']}/audio",
        headers=u_headers,
        files={"file": ("sos.ogg", b"OggS-sos-clip", "audio/ogg")},
    )
    assert no_audio.status_code == 403

    await pg_client.post(
        "/api/v1/consents",
        headers=u_headers,
        json={"purpose": "sos_audio_recording", "policy_version": "2026-11-v1"},
    )
    ok_audio = await pg_client.post(
        f"/api/v1/safety/events/{sos_data['id']}/audio",
        headers=u_headers,
        files={"file": ("sos.ogg", b"OggS-sos-clip", "audio/ogg")},
    )
    assert ok_audio.status_code == 200
    assert ok_audio.json()["has_audio"] is True

    # Duress PIN requires password re-auth and protects duress cancellation (FR-092)
    assert (
        await pg_client.put(
            "/api/v1/safety/duress-pin",
            headers=u_headers,
            json={"duress_pin": "4321", "current_password": "WrongPassword!"},
        )
    ).status_code == 401
    assert (
        await pg_client.put(
            "/api/v1/safety/duress-pin",
            headers=u_headers,
            json={"duress_pin": "4321", "current_password": "StrongPassword123!"},
        )
    ).status_code == 204
    duress = (
        await pg_client.post(
            "/api/v1/safety/duress",
            headers=u_headers,
            json={"trigger_method": "shake"},
        )
    ).json()
    bad_cancel = await pg_client.post(
        f"/api/v1/safety/events/{duress['id']}/cancel",
        headers=u_headers,
        json={"duress_pin": "9999"},
    )
    assert bad_cancel.status_code == 403
    assert bad_cancel.json()["error"]["code"] == "invalid_duress_pin"

    ok_cancel = await pg_client.post(
        f"/api/v1/safety/events/{duress['id']}/cancel",
        headers=u_headers,
        json={"duress_pin": "4321"},
    )
    assert ok_cancel.status_code == 200
    assert ok_cancel.json()["status"] == "cancelled"


async def test_walking_buddy_eligibility_matching_optional_location_and_escalate(
    pg_client: AsyncClient,
    pg_db_session: tuple[AsyncSession, object],
) -> None:
    session, _ = pg_db_session
    await seed_demo_data(session)

    # Regular user without dummy Fayda flag rejected
    reg = await _register(pg_client, "+251955000301", "non_fayda")
    r_headers = {"Authorization": f"Bearer {reg['access_token']}"}
    win_start = (datetime.now(UTC) + timedelta(minutes=10)).isoformat()
    win_end = (datetime.now(UTC) + timedelta(minutes=50)).isoformat()
    body = {
        "origin_area": "Bole Medhanialem",
        "destination_area": "Megenagna",
        "departure_window_start": win_start,
        "departure_window_end": win_end,
        "details": "Walking near main road, wearing a light scarf.",
    }
    no_fayda = await pg_client.post("/api/v1/walking-buddy/requests", headers=r_headers, json=body)
    assert no_fayda.status_code == 403
    assert no_fayda.json()["error"]["code"] == "fayda_eligibility_required"

    # Seeded dummy Fayda users 1 & 2
    b1 = (
        await pg_client.post(
            "/api/v1/auth/login",
            json={"identifier": "+251911000101", "password": "BuddyDemo!2026"},
        )
    ).json()
    b1_headers = {"Authorization": f"Bearer {b1['access_token']}"}
    b2 = (
        await pg_client.post(
            "/api/v1/auth/login",
            json={"identifier": "+251911000102", "password": "BuddyDemo!2026"},
        )
    ).json()
    b2_headers = {"Authorization": f"Bearer {b2['access_token']}"}

    # Missing safety pledge -> 403
    no_pledge = await pg_client.post(
        "/api/v1/walking-buddy/requests",
        headers=b1_headers,
        json=body,
    )
    assert no_pledge.status_code == 403
    assert no_pledge.json()["error"]["code"] == "safety_pledge_required"

    await pg_client.post("/api/v1/auth/safety-pledge", headers=b1_headers)
    await pg_client.post("/api/v1/auth/safety-pledge", headers=b2_headers)

    # Missing confirmed trusted contact -> 403
    no_tc = await pg_client.post("/api/v1/walking-buddy/requests", headers=b1_headers, json=body)
    assert no_tc.status_code == 403
    assert no_tc.json()["error"]["code"] == "trusted_contact_required"

    await _add_confirmed_sms_contact(pg_client, b1_headers, "0911111111")
    await _add_confirmed_sms_contact(pg_client, b2_headers, "0922222222")

    # Both create requests -> find candidate -> propose -> mutual consent -> active match
    req1 = (
        await pg_client.post("/api/v1/walking-buddy/requests", headers=b1_headers, json=body)
    ).json()
    assert "never proves" in req1["safety_disclaimer"]
    req2 = (
        await pg_client.post("/api/v1/walking-buddy/requests", headers=b2_headers, json=body)
    ).json()

    cands = (
        await pg_client.get(
            f"/api/v1/walking-buddy/requests/{req1['id']}/candidates",
            headers=b1_headers,
        )
    ).json()
    assert len(cands) == 1

    match = (
        await pg_client.post(
            "/api/v1/walking-buddy/matches",
            headers=b1_headers,
            json={"my_request_id": req1["id"], "candidate_request_id": req2["id"]},
        )
    ).json()
    assert match["status"] == "proposed"
    assert match["is_initiator"] is True
    assert match["my_consented"] is True
    assert match["partner_consented"] is False
    assert match["partner"]["pseudonym_handle"] == "Verified walker"

    # Buddy 2 consents -> active & reveals handle for direct chat
    active = (
        await pg_client.post(
            f"/api/v1/walking-buddy/matches/{match['id']}/consent",
            headers=b2_headers,
        )
    ).json()
    assert active["status"] == "active"
    assert active["my_consented"] is True
    assert active["partner_consented"] is True
    assert active["partner"]["pseudonym_handle"] == "acacia_fayda_1"

    buddy_chat = (
        await pg_client.post(
            "/api/v1/conversations",
            headers=b1_headers,
            json={"target_profile_id": b2["public_profile_id"]},
        )
    ).json()
    assert buddy_chat["status"] == "active"

    # Optional LocationShareSession attachment
    await pg_client.post(
        "/api/v1/consents",
        headers=b1_headers,
        json={"purpose": "live_location_sharing", "policy_version": "2026-11-v1"},
    )
    loc = (
        await pg_client.post(
            "/api/v1/location-shares",
            headers=b1_headers,
            json={
                "purpose": "walking_buddy",
                "duration_minutes": 45,
                "recipient_profile_ids": [b2["public_profile_id"]],
            },
        )
    ).json()
    attached = await pg_client.post(
        f"/api/v1/walking-buddy/matches/{match['id']}/attach-location",
        headers=b1_headers,
        json={"location_session_id": loc["id"]},
    )
    assert attached.status_code == 200
    assert attached.json()["my_location_session_id"] == loc["id"]

    # Check-in and escalate to SOS
    checkin = await pg_client.post(
        f"/api/v1/walking-buddy/matches/{match['id']}/check-in",
        headers=b1_headers,
    )
    assert checkin.status_code == 200

    sos = await pg_client.post(
        f"/api/v1/walking-buddy/matches/{match['id']}/escalate",
        headers=b1_headers,
    )
    assert sos.status_code == 200
    assert sos.json()["event_type"] == "sos"


async def test_voice_stateless_intent_router(pg_client: AsyncClient) -> None:
    denied = await pg_client.post(
        "/api/v1/voice/interpret",
        json={"transcript": "help me sos", "language": "en", "mic_permission_confirmed": False},
    )
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "mic_permission_required"

    ok = await pg_client.post(
        "/api/v1/voice/interpret",
        json={"transcript": "እርዳታ አደጋ", "language": "am", "mic_permission_confirmed": True},
    )
    assert ok.status_code == 200
    data = ok.json()
    assert data["intent"] == "trigger_sos"
    assert data["audio_retained"] is False


async def test_sos_ignores_unconsented_coordinates(
    pg_client: AsyncClient,
    pg_db_session: tuple[AsyncSession, object],
) -> None:
    from sqlalchemy import select

    from app.modules.safety.models import SafetyEvent

    db, _ = pg_db_session
    user = await _register(pg_client, "+251955000909", "sos_noconsent")
    headers = {"Authorization": f"Bearer {user['access_token']}"}

    sos = await pg_client.post(
        "/api/v1/safety/sos",
        headers=headers,
        json={"trigger_method": "button", "lat": 9.015, "lng": 38.765},
    )
    assert sos.status_code == 201
    event_id = sos.json()["id"]
    row = (
        await db.execute(select(SafetyEvent).where(SafetyEvent.id == event_id))
    ).scalar_one()
    assert row.anchor_lat_encrypted is None
    assert row.anchor_lng_encrypted is None
    assert [d for d in sos.json()["deliveries"] if d["recipient_type"] == "nearby_user"] == []
