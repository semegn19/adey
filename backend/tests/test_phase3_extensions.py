"""Phase 3 extension tests: Forum post likes, own deletion, and 6 seeded Circles."""

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.seed import seed_demo_data


async def test_post_likes_comment_counts_and_own_deletes(
    pg_client: AsyncClient,
    pg_db_session: tuple[AsyncSession, object],
) -> None:
    session, _ = pg_db_session
    await seed_demo_data(session)

    circles = (await pg_client.get("/api/v1/circles")).json()
    assert len(circles) >= 6
    circle_id = circles[0]["id"]

    u1 = (
        await pg_client.post(
            "/api/v1/auth/register",
            json={
                "phone": "+251933000201",
                "password": "StrongPassword123!",
                "pseudonym_handle": "circle_author_1",
            },
        )
    ).json()
    h1 = {"Authorization": f"Bearer {u1['access_token']}"}
    assert (await pg_client.post(f"/api/v1/circles/{circle_id}/join", headers=h1)).status_code == 200

    u2 = (
        await pg_client.post(
            "/api/v1/auth/register",
            json={
                "phone": "+251933000202",
                "password": "StrongPassword123!",
                "pseudonym_handle": "circle_member_2",
            },
        )
    ).json()
    h2 = {"Authorization": f"Bearer {u2['access_token']}"}
    assert (await pg_client.post(f"/api/v1/circles/{circle_id}/join", headers=h2)).status_code == 200

    created = await pg_client.post(
        f"/api/v1/circles/{circle_id}/posts",
        headers=h1,
        json={"title": "Sharing strength", "body": "How do you unwind after a long day?"},
    )
    assert created.status_code == 201
    post_id = created.json()["id"]

    # Member 2 replies and likes post
    reply = await pg_client.post(
        f"/api/v1/posts/{post_id}/comments",
        headers=h2,
        json={"body": "Deep breathing helps me sleep better."},
    )
    assert reply.status_code == 201
    reply_id = reply.json()["id"]

    liked = await pg_client.post(f"/api/v1/posts/{post_id}/like", headers=h2)
    assert liked.status_code == 200
    assert liked.json() == {"post_id": post_id, "liked": True, "like_count": 1}

    saved = await pg_client.post(f"/api/v1/posts/{post_id}/save", headers=h2)
    assert saved.status_code == 200
    assert saved.json() == {"post_id": post_id, "saved": True}

    saved_list = (await pg_client.get("/api/v1/posts?saved_only=true", headers=h2)).json()
    assert any(p["id"] == post_id and p["saved_by_me"] is True for p in saved_list)

    # Verify list_circle_posts returns counts and viewer flags accurately
    posts_for_u2 = (await pg_client.get(f"/api/v1/circles/{circle_id}/posts", headers=h2)).json()
    assert posts_for_u2[0]["like_count"] == 1
    assert posts_for_u2[0]["liked_by_me"] is True
    assert posts_for_u2[0]["saved_by_me"] is True
    assert posts_for_u2[0]["comment_count"] == 1

    unsaved = await pg_client.post(f"/api/v1/posts/{post_id}/save", headers=h2)
    assert unsaved.status_code == 200
    assert unsaved.json() == {"post_id": post_id, "saved": False}

    # Author cannot delete Member 2's reply
    assert (
        await pg_client.delete(
            f"/api/v1/posts/{post_id}/comments/{reply_id}",
            headers=h1,
        )
    ).status_code == 403

    # Member 2 deletes own reply
    assert (
        await pg_client.delete(
            f"/api/v1/posts/{post_id}/comments/{reply_id}",
            headers=h2,
        )
    ).status_code == 204
    assert (await pg_client.get(f"/api/v1/posts/{post_id}/comments")).json() == []

    # Member 2 unlike
    unliked = await pg_client.post(f"/api/v1/posts/{post_id}/like", headers=h2)
    assert unliked.status_code == 200
    assert unliked.json()["liked"] is False
    assert unliked.json()["like_count"] == 0

    # Author deletes own post
    assert (await pg_client.delete(f"/api/v1/posts/{post_id}", headers=h1)).status_code == 204
    assert (await pg_client.get(f"/api/v1/posts/{post_id}")).status_code == 404
