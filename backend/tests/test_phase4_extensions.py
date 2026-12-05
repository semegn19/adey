"""Phase 4 extension tests: structured diary, incoming/stop-all location, and buddy lists."""

from datetime import UTC, datetime, timedelta

from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.seed import seed_demo_data


async def test_structured_diary_incoming_shares_and_buddy_lists(
    pg_client: AsyncClient,
    pg_db_session: tuple[AsyncSession, object],
) -> None:
    session, _ = pg_db_session
    await seed_demo_data(session)

    # Seeded dummy Fayda user 1 & 2
    l1 = (
        await pg_client.post(
            "/api/v1/auth/login",
            json={"identifier": "+251911000101", "password": "BuddyDemo!2026"},
        )
    ).json()
    h1 = {"Authorization": f"Bearer {l1['access_token']}"}
    p1_id = l1["public_profile_id"]

    l2 = (
        await pg_client.post(
            "/api/v1/auth/login",
            json={"identifier": "+251911000102", "password": "BuddyDemo!2026"},
        )
    ).json()
    h2 = {"Authorization": f"Bearer {l2['access_token']}"}
    p2_id = l2["public_profile_id"]

    # 1. Structured diary fields + export
    created = await pg_client.post(
        "/api/v1/diary/entries",
        headers=h1,
        json={
            "title": "Evening confrontation",
            "narrative": "Verbal threats near the gate.",
            "category": "emotional",
            "person": "Alias A",
            "relationship": "Neighbor",
            "location_text": "Gate B",
            "witnesses": "Guard B",
            "impact": "Shaken and anxious",
            "next_steps": "Stay with sister tonight",
        },
    )
    assert created.status_code == 201
    entry = created.json()
    assert entry["category"] == "emotional"
    assert entry["person"] == "Alias A"
    assert entry["next_steps"] == "Stay with sister tonight"

    denied_export = await pg_client.get("/api/v1/diary/export", headers=h1)
    assert denied_export.status_code == 401

    exported = await pg_client.get(
        "/api/v1/diary/export",
        headers={**h1, "X-Reauth-Password": "BuddyDemo!2026"},
    )
    assert exported.status_code == 200
    assert exported.json()["entries"][0]["witnesses"] == "Guard B"

    # 2. Live location sharing incoming + stop-all
    await pg_client.post(
        "/api/v1/consents",
        headers=h1,
        json={"purpose": "live_location_sharing", "policy_version": "2026-11-v1"},
    )
    share = (
        await pg_client.post(
            "/api/v1/location-shares",
            headers=h1,
            json={
                "purpose": "trusted_contact",
                "duration_minutes": 15,
                "recipient_profile_ids": [p2_id],
            },
        )
    ).json()
    ping = await pg_client.post(
        f"/api/v1/location-shares/{share['id']}/ping",
        headers=h1,
        json={"lat": 9.03, "lng": 38.74},
    )
    assert ping.status_code == 200

    incoming = (await pg_client.get("/api/v1/location-shares/incoming", headers=h2)).json()
    assert len(incoming) == 1
    assert incoming[0]["owner_pseudonym"] == l1["pseudonym_handle"]
    assert incoming[0]["last_lat"] == 9.03

    # Coordinates are stored encrypted at rest in Postgres (no plaintext float column)
    raw_loc = (
        await session.execute(
            text(
                "SELECT last_lat_encrypted, last_lng_encrypted "
                "FROM location_share_sessions WHERE id = :lid"
            ),
            {"lid": share["id"]},
        )
    ).one()
    assert raw_loc.last_lat_encrypted and "9.03" not in raw_loc.last_lat_encrypted
    assert raw_loc.last_lng_encrypted and "38.74" not in raw_loc.last_lng_encrypted

    stopped = (await pg_client.post("/api/v1/location-shares/stop-all", headers=h1)).json()
    assert stopped["stopped"] == 1
    assert (await pg_client.get("/api/v1/location-shares/incoming", headers=h2)).json() == []

    # 3. Walking Buddy GET requests & matches list
    await pg_client.post("/api/v1/auth/safety-pledge", headers=h1)
    await pg_client.post("/api/v1/auth/safety-pledge", headers=h2)
    for headers in (h1, h2):
        await pg_client.post(
            "/api/v1/consents",
            headers=headers,
            json={"purpose": "trusted_contact_sharing", "policy_version": "2026-11-v1"},
        )
        tc = (
            await pg_client.post(
                "/api/v1/trusted-contacts",
                headers=headers,
                json={"display_name": "Sister", "contact_channel": "sms", "phone": "+251911000999"},
            )
        ).json()
        await pg_client.post(
            f"/api/v1/trusted-contacts/{tc['id']}/confirm",
            headers=headers,
            json={"confirmation_code": tc["simulated_confirmation_code"]},
        )

    now = datetime.now(UTC)
    req1 = (
        await pg_client.post(
            "/api/v1/walking-buddy/requests",
            headers=h1,
            json={
                "origin_area": "Bole",
                "destination_area": "Megenagna",
                "departure_window_start": (now + timedelta(minutes=10)).isoformat(),
                "departure_window_end": (now + timedelta(minutes=40)).isoformat(),
            },
        )
    ).json()
    req2 = (
        await pg_client.post(
            "/api/v1/walking-buddy/requests",
            headers=h2,
            json={
                "origin_area": "Bole",
                "destination_area": "Megenagna",
                "departure_window_start": (now + timedelta(minutes=10)).isoformat(),
                "departure_window_end": (now + timedelta(minutes=40)).isoformat(),
            },
        )
    ).json()

    my_reqs = (await pg_client.get("/api/v1/walking-buddy/requests", headers=h1)).json()
    assert [r["id"] for r in my_reqs] == [req1["id"]]

    match = (
        await pg_client.post(
            "/api/v1/walking-buddy/matches",
            headers=h1,
            json={"my_request_id": req1["id"], "candidate_request_id": req2["id"]},
        )
    ).json()
    my_matches = (await pg_client.get("/api/v1/walking-buddy/matches", headers=h2)).json()
    assert [m["id"] for m in my_matches] == [match["id"]]
    assert p1_id
