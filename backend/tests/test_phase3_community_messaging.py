"""Phase 3 integration tests: Circles, Forum, 3-strike Moderation, Educational, Private Chat."""

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.auth.models import UserAccount
from app.modules.messaging.models import Message
from app.seed import seed_demo_data


async def _register_user(client: AsyncClient, phone: str, handle: str) -> dict:
    resp = await client.post(
        "/api/v1/auth/register",
        json={"phone": phone, "password": "StrongPassword123!", "pseudonym_handle": handle},
    )
    assert resp.status_code == 201
    return resp.json()


async def _create_verified_professional(
    client: AsyncClient,
    ver_headers: dict[str, str],
    phone: str,
    handle: str,
) -> dict:
    user = await _register_user(client, phone, handle)
    u_headers = {"Authorization": f"Bearer {user['access_token']}"}
    apply = await client.post(
        "/api/v1/verification/apply/professional",
        headers=u_headers,
        json={
            "specialty": "psychological",
            "license_number_ref": "PSY-2026-10",
            "verification_contact_notes": "Call clinic front desk",
        },
    )
    assert apply.status_code == 201
    app_id = apply.json()["id"]
    rev = await client.post(
        f"/api/v1/verifier/applications/{app_id}/review",
        headers=ver_headers,
        json={"decision": "approved", "contact_checked": True, "evidence_checked": True},
    )
    assert rev.status_code == 200
    # Re-login so JWT claims include updated roles
    login = await client.post(
        "/api/v1/auth/login",
        json={"identifier": phone, "password": "StrongPassword123!"},
    )
    return login.json()


async def test_circles_guest_read_advisory_flags_and_3_strike_moderation(
    pg_client: AsyncClient,
    pg_db_session: tuple[AsyncSession, object],
) -> None:
    session, _ = pg_db_session
    await seed_demo_data(session)

    # Guest can list public Circles and read posts
    circles_resp = await pg_client.get("/api/v1/circles")
    assert circles_resp.status_code == 200
    circle_id = circles_resp.json()[0]["id"]
    assert circles_resp.json()[0]["has_assigned_moderator"] is False

    # Guest cannot post
    guest = (await pg_client.post("/api/v1/auth/guest", json={"preferred_lang": "en"})).json()
    assert (
        await pg_client.post(
            f"/api/v1/circles/{circle_id}/posts",
            headers={"Authorization": f"Bearer {guest['guest_token']}"},
            json={"title": "Hello", "body": "Guest post"},
        )
    ).status_code == 403

    # Registered user joins open Circle, toggles notifications, posts PII -> advisory flag only
    user = await _register_user(pg_client, "+251933000101", "sage_circle_1")
    u_headers = {"Authorization": f"Bearer {user['access_token']}"}

    join_resp = await pg_client.post(f"/api/v1/circles/{circle_id}/join", headers=u_headers)
    assert join_resp.status_code == 200
    assert join_resp.json()["status"] == "active"

    notif_resp = await pg_client.patch(
        f"/api/v1/circles/{circle_id}/notifications",
        headers=u_headers,
        json={"notifications_enabled": False, "digest_mode": "muted"},
    )
    assert notif_resp.status_code == 200
    assert notif_resp.json()["notifications_enabled"] is False

    # Post containing a phone number triggers advisory flag (FR-054) but stays visible (FR-055)
    p1 = await pg_client.post(
        f"/api/v1/circles/{circle_id}/posts",
        headers=u_headers,
        json={"title": "Call me", "body": "Reach me on +251911223344 anytime"},
    )
    assert p1.status_code == 201
    post1_id = p1.json()["id"]

    # Guest reads the post cleanly without seeing private user fields
    guest_posts = (await pg_client.get(f"/api/v1/circles/{circle_id}/posts")).json()
    assert len(guest_posts) == 1
    assert guest_posts[0]["author"]["pseudonym_handle"] == "sage_circle_1"
    assert "phone" not in guest_posts[0]["author"]

    # Login moderator and verify advisory flag is attached to open case
    mod = (
        await pg_client.post(
            "/api/v1/auth/login",
            json={"identifier": "+251900000003", "password": "ModeratorDemo!2026"},
        )
    ).json()
    m_headers = {"Authorization": f"Bearer {mod['access_token']}"}

    cases = (await pg_client.get("/api/v1/moderator/cases", headers=m_headers)).json()
    assert len(cases) == 1
    assert cases[0]["advisory_flags"][0]["is_advisory"] is True

    # Strike 1 -> user warned
    r1 = await pg_client.post(
        f"/api/v1/moderator/cases/{cases[0]['id']}/resolve",
        headers=m_headers,
        json={"resolution": "removed", "apply_strike": True, "resolution_notes": "PII exposed"},
    )
    assert r1.status_code == 200
    assert (await pg_client.get(f"/api/v1/posts/{post1_id}")).status_code == 404

    acc = (
        await session.execute(select(UserAccount).where(UserAccount.phone == "+251933000101"))
    ).scalar_one()
    assert acc.strike_count == 1
    assert acc.moderation_status == "warned"

    # Strike 2 -> user creates another post, gets reported and suspended
    p2 = (
        await pg_client.post(
            f"/api/v1/circles/{circle_id}/posts",
            headers=u_headers,
            json={"title": "Second post", "body": "More harmful advice"},
        )
    ).json()
    reporter = await _register_user(pg_client, "+251933000102", "helper_rep")
    rep_headers = {"Authorization": f"Bearer {reporter['access_token']}"}
    await pg_client.post(
        "/api/v1/reports",
        headers=rep_headers,
        json={"target_type": "post", "target_id": p2["id"], "reason": "harmful_advice"},
    )
    open_cases = (
        await pg_client.get("/api/v1/moderator/cases", headers=m_headers, params={"status": "open"})
    ).json()
    await pg_client.post(
        f"/api/v1/moderator/cases/{open_cases[0]['id']}/resolve",
        headers=m_headers,
        json={"resolution": "removed", "apply_strike": True},
    )

    await session.refresh(acc)
    assert acc.strike_count == 2
    assert acc.moderation_status == "suspended"

    # Suspended user cannot post
    blocked_post = await pg_client.post(
        f"/api/v1/circles/{circle_id}/posts",
        headers=u_headers,
        json={"title": "Blocked while suspended", "body": "Test"},
    )
    assert blocked_post.status_code == 403
    assert blocked_post.json()["error"]["code"] == "account_suspended"

    # Simulate expiry of suspension to test Strike 3 -> permanent ban
    acc.suspended_until = None
    await session.commit()
    p3 = (
        await pg_client.post(
            f"/api/v1/circles/{circle_id}/posts",
            headers=u_headers,
            json={"title": "Third offense", "body": "Repeated violation"},
        )
    ).json()
    await pg_client.post(
        "/api/v1/reports",
        headers=rep_headers,
        json={"target_type": "post", "target_id": p3["id"], "reason": "harassment"},
    )
    open_cases2 = (
        await pg_client.get("/api/v1/moderator/cases", headers=m_headers, params={"status": "open"})
    ).json()
    await pg_client.post(
        f"/api/v1/moderator/cases/{open_cases2[0]['id']}/resolve",
        headers=m_headers,
        json={"resolution": "removed", "apply_strike": True},
    )
    await session.refresh(acc)
    assert acc.strike_count == 3
    assert acc.moderation_status == "banned"
    assert acc.is_active is False
    assert (await pg_client.get("/api/v1/me/account", headers=u_headers)).status_code == 401


async def test_educational_content_requires_approval(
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

    prof = await _create_verified_professional(pg_client, ver_headers, "+251933000201", "dr_selam")
    p_headers = {"Authorization": f"Bearer {prof['access_token']}"}

    regular = await _register_user(pg_client, "+251933000202", "reg_reader")
    r_headers = {"Authorization": f"Bearer {regular['access_token']}"}

    # Regular user cannot submit educational content
    assert (
        await pg_client.post(
            "/api/v1/educational",
            headers=r_headers,
            json={
                "title_i18n": {"en": "Unauthorized"},
                "summary_i18n": {"en": "Nope"},
                "body_i18n": {"en": "Nope"},
            },
        )
    ).status_code == 403

    # Verified professional submits -> pending_review (hidden until approved)
    created = await pg_client.post(
        "/api/v1/educational",
        headers=p_headers,
        json={
            "media_type": "article",
            "title_i18n": {"en": "Trauma Grounding Basics"},
            "summary_i18n": {"en": "Gentle coping tools."},
            "body_i18n": {"en": "Detailed supportive guide."},
            "tags": ["healing"],
        },
    )
    assert created.status_code == 201
    edu_id = created.json()["id"]
    assert created.json()["status"] == "pending_review"
    assert (await pg_client.get(f"/api/v1/educational/{edu_id}")).status_code == 404

    # Approved -> visible to public with verified author attribution
    approved = await pg_client.post(
        f"/api/v1/verifier/educational/{edu_id}/review",
        headers=ver_headers,
        json={"decision": "approved", "notes": "Reviewed clinical accuracy."},
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "published"
    pub = await pg_client.get(f"/api/v1/educational/{edu_id}")
    assert pub.status_code == 200
    assert pub.json()["author_pseudonym"] == "dr_selam"

    # Seeded starter reading posts are published & filterable by media_type, tag, and q
    blogs = await pg_client.get("/api/v1/educational", params={"media_type": "blog"})
    assert blogs.status_code == 200
    assert len(blogs.json()) >= 2
    assert all(item["media_type"] == "blog" for item in blogs.json())

    search = await pg_client.get("/api/v1/educational", params={"q": "softer day"})
    assert search.status_code == 200
    assert any("softer day" in item["title"]["text"].lower() for item in search.json())


async def test_private_messaging_fr062_peer_requests_and_blocking(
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

    prof = await _create_verified_professional(
        pg_client,
        ver_headers,
        "+251933000301",
        "counselor_1",
    )
    prof_headers = {"Authorization": f"Bearer {prof['access_token']}"}

    alice = await _register_user(pg_client, "+251933000302", "alice_peer")
    alice_headers = {"Authorization": f"Bearer {alice['access_token']}"}

    bob = await _register_user(pg_client, "+251933000303", "bob_peer")
    bob_headers = {"Authorization": f"Bearer {bob['access_token']}"}

    # FR-062: Professional cannot initiate unsolicited DM with regular user
    unsolicited = await pg_client.post(
        "/api/v1/conversations",
        headers=prof_headers,
        json={"target_profile_id": alice["public_profile_id"], "initial_message": "Hi"},
    )
    assert unsolicited.status_code == 403
    assert unsolicited.json()["error"]["code"] == "professional_unsolicited_dm_forbidden"

    # User initiating chat with verified professional becomes active & delivers immediately
    u2p = await pg_client.post(
        "/api/v1/conversations",
        headers=alice_headers,
        json={
            "target_profile_id": prof["public_profile_id"],
            "initial_message": "Hello, I would like guidance.",
        },
    )
    assert u2p.status_code == 201
    assert u2p.json()["status"] == "active"
    assert u2p.json()["initial_delivered_message"]["body"] == "Hello, I would like guidance."

    # Encrypted at rest in DB
    stored_msg = (await session.execute(select(Message))).scalars().first()
    assert stored_msg is not None
    assert "guidance" not in stored_msg.body_encrypted

    # Peer-to-peer conversation starts as pending_request until recipient accepts
    peer_req = await pg_client.post(
        "/api/v1/conversations",
        headers=alice_headers,
        json={"target_profile_id": bob["public_profile_id"]},
    )
    assert peer_req.status_code == 201
    peer_conv_id = peer_req.json()["id"]
    assert peer_req.json()["status"] == "pending_request"

    # Cannot send messages while pending_request
    assert (
        await pg_client.post(
            f"/api/v1/conversations/{peer_conv_id}/messages",
            headers=alice_headers,
            json={"body": "Too early"},
        )
    ).status_code == 403

    # Bob accepts -> now active and messaging works
    acc_resp = await pg_client.post(
        f"/api/v1/conversations/{peer_conv_id}/accept",
        headers=bob_headers,
    )
    assert acc_resp.status_code == 200
    assert acc_resp.json()["status"] == "active"

    sent = await pg_client.post(
        f"/api/v1/conversations/{peer_conv_id}/messages",
        headers=alice_headers,
        json={"body": "Thank you for connecting!"},
    )
    assert sent.status_code == 201

    # Alice can leave/archive a conversation without blocking Bob (E2)
    leave_resp = await pg_client.post(
        f"/api/v1/conversations/{peer_conv_id}/leave",
        headers=alice_headers,
    )
    assert leave_resp.status_code == 204
    alice_convs = (await pg_client.get("/api/v1/conversations", headers=alice_headers)).json()
    assert all(c["id"] != peer_conv_id for c in alice_convs)
    bob_convs = (await pg_client.get("/api/v1/conversations", headers=bob_headers)).json()
    assert any(c["id"] == peer_conv_id for c in bob_convs)

    # Bob blocks Alice -> messaging stops
    assert (
        await pg_client.post(
            f"/api/v1/users/{alice['public_profile_id']}/block",
            headers=bob_headers,
        )
    ).status_code == 204
    assert (
        await pg_client.post(
            f"/api/v1/conversations/{peer_conv_id}/messages",
            headers=alice_headers,
            json={"body": "After block"},
        )
    ).status_code == 403

    # WebSocket short-lived single-use ticket flow + ?token= rejection
    from fastapi import WebSocketDisconnect

    from app.modules.messaging.router import chat_websocket

    ticket_resp = await pg_client.post("/api/v1/ws/ticket", headers=bob_headers)
    assert ticket_resp.status_code == 200
    ws_ticket = ticket_resp.json()["ws_ticket"]
    assert ticket_resp.json()["expires_in"] == 60

    class _FakeWebSocket:
        def __init__(self, frames: list[dict] | None = None) -> None:
            self.headers: dict[str, str] = {}
            self._frames = list(frames or [])
            self.sent: list[dict] = []
            self.closed_code: int | None = None
            self.accepted = False

        async def accept(self, subprotocol: str | None = None) -> None:
            self.accepted = True

        async def close(self, code: int = 1000) -> None:
            self.closed_code = code

        async def receive_json(self) -> dict:
            if not self._frames:
                raise WebSocketDisconnect(code=1000)
            return self._frames.pop(0)

        async def send_json(self, data: dict) -> None:
            self.sent.append(data)

    # Passing long-lived access JWT in ?token= is rejected immediately
    rejected_ws = _FakeWebSocket()
    await chat_websocket(rejected_ws, session, token=bob["access_token"])  # type: ignore[arg-type]
    assert rejected_ws.closed_code == 1008
    assert not rejected_ws.accepted

    # Post-connect auth frame with single-use ws_ticket succeeds and answers ping
    ok_ws = _FakeWebSocket(frames=[{"action": "auth", "ticket": ws_ticket}, {"action": "ping"}])
    await chat_websocket(ok_ws, session)  # type: ignore[arg-type]
    assert ok_ws.closed_code is None
    assert {"event": "authenticated"} in ok_ws.sent
    assert {"event": "pong"} in ok_ws.sent

    # Replaying the same single-use ws_ticket fails with 1008
    replay_ws = _FakeWebSocket(frames=[{"action": "auth", "ticket": ws_ticket}])
    await chat_websocket(replay_ws, session)  # type: ignore[arg-type]
    assert replay_ws.closed_code == 1008
