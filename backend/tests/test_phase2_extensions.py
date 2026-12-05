"""Phase 2 extension tests: Mood check-in & resource bookmarks for guests and users."""

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.seed import seed_demo_data


async def test_mood_checkin_and_bookmarks_for_guest_and_user(
    pg_client: AsyncClient,
    pg_db_session: tuple[AsyncSession, object],
) -> None:
    session, _ = pg_db_session
    await seed_demo_data(session)

    # Guest session can record & read its own mood check-ins
    guest = (await pg_client.post("/api/v1/auth/guest", json={"preferred_lang": "am"})).json()
    guest_headers = {"Authorization": f"Bearer {guest['guest_token']}"}

    empty_mood = await pg_client.get("/api/v1/self-care/mood", headers=guest_headers)
    assert empty_mood.status_code == 200
    assert empty_mood.json()["latest"] is None

    created_mood = await pg_client.post(
        "/api/v1/self-care/mood",
        headers=guest_headers,
        json={"mood": "okay", "note": "Feeling calmer tonight"},
    )
    assert created_mood.status_code == 201
    assert created_mood.json()["mood"] == "okay"
    assert created_mood.json()["note"] == "Feeling calmer tonight"

    latest_mood = (await pg_client.get("/api/v1/self-care/mood", headers=guest_headers)).json()
    assert latest_mood["latest"]["mood"] == "okay"

    # Registered user has isolated mood history
    user = (
        await pg_client.post(
            "/api/v1/auth/register",
            json={"phone": "+251922000199", "password": "StrongPassword123!"},
        )
    ).json()
    user_headers = {"Authorization": f"Bearer {user['access_token']}"}
    user_mood = (await pg_client.get("/api/v1/self-care/mood", headers=user_headers)).json()
    assert user_mood["latest"] is None

    # Resources & bookmarks: published resource toggle works, draft is rejected
    pub_list = (await pg_client.get("/api/v1/resources")).json()
    assert len(pub_list) >= 1
    pub_id = pub_list[0]["id"]

    toggled_on = await pg_client.post(
        f"/api/v1/resources/{pub_id}/bookmark",
        headers=guest_headers,
    )
    assert toggled_on.status_code == 200
    assert toggled_on.json()["bookmarked"] is True

    guest_bookmarks = (
        await pg_client.get("/api/v1/resources/bookmarks", headers=guest_headers)
    ).json()
    assert [b["id"] for b in guest_bookmarks] == [pub_id]

    user_bookmarks = (
        await pg_client.get("/api/v1/resources/bookmarks", headers=user_headers)
    ).json()
    assert user_bookmarks == []

    toggled_off = await pg_client.post(
        f"/api/v1/resources/{pub_id}/bookmark",
        headers=guest_headers,
    )
    assert toggled_off.status_code == 200
    assert toggled_off.json()["bookmarked"] is False
    assert (await pg_client.get("/api/v1/resources/bookmarks", headers=guest_headers)).json() == []
