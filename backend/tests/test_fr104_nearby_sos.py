"""PostgreSQL integration tests for FR-104 Nearby-User SOS Notifications."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.storage import LocalEncryptedStorageAdapter
from app.modules.auth.models import UserAccount
from app.modules.community.models import ContentReport
from app.modules.retention.service import run_retention_sweep
from app.modules.safety.models import NearbyResponderPresence, SafetyEvent
from app.modules.trusted_contacts.models import TrustedContact


async def _register_user(
    client: AsyncClient,
    *,
    phone: str,
    handle: str,
) -> tuple[str, str]:
    reg = await client.post(
        "/api/v1/auth/register",
        json={"phone": phone, "password": "SafePassword123!", "pseudonym_handle": handle},
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]
    me = await client.get("/api/v1/me/account", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    return token, me.json()["id"]


async def _make_restricted_eligible(
    client: AsyncClient,
    db: AsyncSession,
    *,
    token: str,
    user_id: str,
) -> None:
    acc = (await db.execute(select(UserAccount).where(UserAccount.id == user_id))).scalar_one()
    acc.is_fayda_verified_dummy = True
    await db.commit()

    pledge = await client.post(
        "/api/v1/auth/safety-pledge",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert pledge.status_code == 200

    db.add(
        TrustedContact(
            owner_user_id=user_id,
            display_name="Sister",
            contact_channel="in_app",
            target_user_id=user_id,
            status="confirmed",
        )
    )
    await db.commit()


async def test_fr104_consent_eligibility_automatic_broadcast_and_live_distance(
    pg_client: AsyncClient,
    pg_db_session: tuple[AsyncSession, Path],
) -> None:
    db, tmp_path = pg_db_session

    # Register sender, eligible nearby responder, and ineligible regular user
    sender_tok, sender_id = await _register_user(
        pg_client, phone="+251911700001", handle="survivor_bole"
    )
    resp_tok, resp_id = await _register_user(
        pg_client, phone="+251911700002", handle="helper_bole"
    )
    inelig_tok, _ = await _register_user(
        pg_client, phone="+251911700003", handle="unverified_user"
    )

    # Ineligible user cannot opt into nearby presence
    deny_inelig = await pg_client.put(
        "/api/v1/safety/nearby/presence",
        json={"is_available": True, "lat": 8.9806, "lng": 38.7578, "radius_meters": 1000},
        headers={"Authorization": f"Bearer {inelig_tok}"},
    )
    assert deny_inelig.status_code == 403

    await _make_restricted_eligible(pg_client, db, token=resp_tok, user_id=resp_id)

    # Eligible responder without nearby_sos_responder consent is still rejected
    deny_no_consent = await pg_client.put(
        "/api/v1/safety/nearby/presence",
        json={"is_available": True, "lat": 8.9806, "lng": 38.7578, "radius_meters": 1000},
        headers={"Authorization": f"Bearer {resp_tok}"},
    )
    assert deny_no_consent.status_code == 403
    assert deny_no_consent.json()["error"]["code"] == "consent_required"

    # Grant responder consent and enable presence ~500m away from sender point (8.9806, 38.7578)
    g1 = await pg_client.post(
        "/api/v1/consents",
        json={"purpose": "nearby_sos_responder", "policy_version": "2026-12-v1"},
        headers={"Authorization": f"Bearer {resp_tok}"},
    )
    assert g1.status_code == 200

    pres = await pg_client.put(
        "/api/v1/safety/nearby/presence",
        json={"is_available": True, "lat": 8.9850, "lng": 38.7578, "radius_meters": 1500},
        headers={"Authorization": f"Bearer {resp_tok}"},
    )
    assert pres.status_code == 200
    assert pres.json()["is_available"] is True
    assert "not proof" in pres.json()["eligibility_notice"].lower()

    # Sender requesting explicit nearby broadcast without consent -> 403
    no_broadcast_consent = await pg_client.post(
        "/api/v1/safety/sos",
        json={
            "trigger_method": "button",
            "notify_nearby_users": True,
            "lat": 8.9806,
            "lng": 38.7578,
        },
        headers={"Authorization": f"Bearer {sender_tok}"},
    )
    assert no_broadcast_consent.status_code == 403

    # Duress alert explicitly requesting nearby broadcast -> 400 forbidden
    duress_block = await pg_client.post(
        "/api/v1/safety/duress",
        json={
            "trigger_method": "button",
            "notify_nearby_users": True,
            "lat": 8.9806,
            "lng": 38.7578,
        },
        headers={"Authorization": f"Bearer {sender_tok}"},
    )
    assert duress_block.status_code == 400
    assert duress_block.json()["error"]["code"] == "duress_nearby_forbidden"

    # Sender grants nearby_sos_broadcast consent -> /safety/sos automatically broadcasts nearby!
    g2 = await pg_client.post(
        "/api/v1/consents",
        json={"purpose": "nearby_sos_broadcast", "policy_version": "2026-12-v1"},
        headers={"Authorization": f"Bearer {sender_tok}"},
    )
    assert g2.status_code == 200

    sos = await pg_client.post(
        "/api/v1/safety/sos",
        json={"trigger_method": "button", "lat": 8.980612, "lng": 38.757812},
        headers={"Authorization": f"Bearer {sender_tok}"},
    )
    assert sos.status_code == 201
    sos_data = sos.json()
    nearby_deliveries = [
        d for d in sos_data["deliveries"] if d["recipient_type"] == "nearby_user"
    ]
    assert len(nearby_deliveries) == 1
    assert nearby_deliveries[0]["recipient_ref"] == "Nearby responder #1"
    delivery_id = nearby_deliveries[0]["id"]

    # Responder sees coarse alert WITHOUT sender_handle or exact GPS before acknowledgement
    inbox = await pg_client.get(
        "/api/v1/safety/nearby/alerts",
        headers={"Authorization": f"Bearer {resp_tok}"},
    )
    assert inbox.status_code == 200
    alerts = inbox.json()
    assert len(alerts) == 1
    assert alerts[0]["delivery_id"] == delivery_id
    assert alerts[0]["sender_handle"] is None
    assert alerts[0]["coarse_lat"] != 8.980612
    assert alerts[0]["current_distance_meters"] is None
    assert "voluntary" in alerts[0]["safety_expectation_notice"].lower()

    # Responder acknowledges and agrees to live distance -> pseudonym handle revealed!
    ack = await pg_client.post(
        f"/api/v1/safety/nearby/alerts/{delivery_id}/respond",
        json={"action": "checking_safely", "agree_live_distance": True},
        headers={"Authorization": f"Bearer {resp_tok}"},
    )
    assert ack.status_code == 200
    ack_data = ack.json()
    assert ack_data["delivery_status"] == "acknowledged"
    assert ack_data["event_status"] == "acknowledged"
    assert ack_data["sender_handle"] == "survivor_bole"
    assert ack_data["live_distance_agreed"] is True

    # Responder moves closer twice -> live distance updates and trend shows "closer"
    move1 = await pg_client.post(
        f"/api/v1/safety/nearby/alerts/{delivery_id}/distance-update",
        json={"lat": 8.9830, "lng": 38.7578},
        headers={"Authorization": f"Bearer {resp_tok}"},
    )
    assert move1.status_code == 200
    d1 = move1.json()["current_distance_meters"]
    assert move1.json()["trend"] == "closer"

    move2 = await pg_client.post(
        f"/api/v1/safety/nearby/alerts/{delivery_id}/distance-update",
        json={"lat": 8.9815, "lng": 38.7578},
        headers={"Authorization": f"Bearer {resp_tok}"},
    )
    assert move2.status_code == 200
    assert move2.json()["current_distance_meters"] < d1
    assert move2.json()["trend"] == "closer"

    # Second SOS during 10-minute cooldown does not trigger nearby broadcast spam
    sos2 = await pg_client.post(
        "/api/v1/safety/sos",
        json={"trigger_method": "button", "lat": 8.9806, "lng": 38.7578},
        headers={"Authorization": f"Bearer {sender_tok}"},
    )
    assert sos2.status_code == 201
    assert [d for d in sos2.json()["deliveries"] if d["recipient_type"] == "nearby_user"] == []

    # Cancel first SOS -> encrypted anchor cleared and further live distance updates rejected
    cancel = await pg_client.post(
        f"/api/v1/safety/events/{sos_data['id']}/cancel",
        json={},
        headers={"Authorization": f"Bearer {sender_tok}"},
    )
    assert cancel.status_code == 200

    move_after_close = await pg_client.post(
        f"/api/v1/safety/nearby/alerts/{delivery_id}/distance-update",
        json={"lat": 8.9810, "lng": 38.7578},
        headers={"Authorization": f"Bearer {resp_tok}"},
    )
    assert move_after_close.status_code == 400

    event_row = (
        await db.execute(select(SafetyEvent).where(SafetyEvent.id == sos_data["id"]))
    ).scalar_one()
    assert event_row.anchor_lat_encrypted is None

    # Withdrawing responder consent immediately deletes presence coordinates
    wd = await pg_client.post(
        "/api/v1/consents/nearby_sos_responder/withdraw",
        headers={"Authorization": f"Bearer {resp_tok}"},
    )
    assert wd.status_code == 200
    remaining_presence = (
        await db.execute(
            select(NearbyResponderPresence).where(NearbyResponderPresence.user_id == resp_id)
        )
    ).scalar_one_or_none()
    assert remaining_presence is None

    # Verify unused parameter silence check + storage sweep works on expired presence
    db.add(
        NearbyResponderPresence(
            user_id=sender_id,
            lat_coarse=8.982,
            lng_coarse=38.758,
            radius_meters=500,
            is_available=True,
            expires_at=datetime.now(UTC) - timedelta(minutes=5),
        )
    )
    await db.commit()
    sweep = await run_retention_sweep(db, LocalEncryptedStorageAdapter(base_dir=tmp_path))
    assert sweep.purged_nearby_presences == 1


async def test_fr104_abuse_report_blocks_future_alerts_from_sender(
    pg_client: AsyncClient,
    pg_db_session: tuple[AsyncSession, Path],
) -> None:
    db, _ = pg_db_session
    sender_tok, _ = await _register_user(pg_client, phone="+251911700011", handle="spam_sender")
    resp_tok, resp_id = await _register_user(
        pg_client, phone="+251911700012", handle="safe_helper"
    )
    await _make_restricted_eligible(pg_client, db, token=resp_tok, user_id=resp_id)

    await pg_client.post(
        "/api/v1/consents",
        json={"purpose": "nearby_sos_responder", "policy_version": "2026-12-v1"},
        headers={"Authorization": f"Bearer {resp_tok}"},
    )
    await pg_client.post(
        "/api/v1/consents",
        json={"purpose": "nearby_sos_broadcast", "policy_version": "2026-12-v1"},
        headers={"Authorization": f"Bearer {sender_tok}"},
    )
    await pg_client.put(
        "/api/v1/safety/nearby/presence",
        json={"is_available": True, "lat": 8.9806, "lng": 38.7578, "radius_meters": 1000},
        headers={"Authorization": f"Bearer {resp_tok}"},
    )

    sos = await pg_client.post(
        "/api/v1/safety/sos",
        json={"trigger_method": "button", "lat": 8.9806, "lng": 38.7578},
        headers={"Authorization": f"Bearer {sender_tok}"},
    )
    assert sos.status_code == 201
    delivery_id = [
        d for d in sos.json()["deliveries"] if d["recipient_type"] == "nearby_user"
    ][0]["id"]

    report = await pg_client.post(
        f"/api/v1/safety/nearby/alerts/{delivery_id}/report",
        json={"reason": "false_luring_alert", "details": "Suspicious spam", "block_sender": True},
        headers={"Authorization": f"Bearer {resp_tok}"},
    )
    assert report.status_code == 204

    reports = (await db.execute(select(ContentReport))).scalars().all()
    assert len(reports) == 1
    assert reports[0].target_type == "nearby_sos_event"

    # Reset cooldown timestamp in DB and fire another SOS -> blocked responder excluded
    ev = (await db.execute(select(SafetyEvent))).scalar_one()
    ev.nearby_broadcast_sent_at = datetime.now(UTC) - timedelta(hours=1)
    await db.commit()

    sos_after_block = await pg_client.post(
        "/api/v1/safety/sos",
        json={"trigger_method": "button", "lat": 8.9806, "lng": 38.7578},
        headers={"Authorization": f"Bearer {sender_tok}"},
    )
    assert sos_after_block.status_code == 201
    assert [
        d for d in sos_after_block.json()["deliveries"] if d["recipient_type"] == "nearby_user"
    ] == []
