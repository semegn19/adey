"""Tests for rate limiting, login brute-force lockout, and WAF/security headers (NFR-010)."""

from httpx import AsyncClient


async def test_waf_security_headers_size_limits_and_path_traversal(client: AsyncClient) -> None:
    health = await client.get("/health")
    assert health.status_code == 200
    assert health.headers["X-Content-Type-Options"] == "nosniff"
    assert health.headers["X-Frame-Options"] == "DENY"
    assert health.headers["Referrer-Policy"] == "no-referrer"

    guest = await client.post("/api/v1/auth/guest", json={"preferred_lang": "en"})
    assert guest.status_code == 200
    assert guest.headers["Cache-Control"] == "no-store"

    # Path traversal (URL-encoded so client does not normalize before sending) rejected by WAF
    traversal = await client.get("/api/v1/directory/%2e%2e/%2e%2e/etc/passwd")
    assert traversal.status_code == 400
    assert traversal.json()["error"]["code"] == "waf_blocked_request"

    # Oversized JSON Content-Length rejected with 413
    oversized = await client.post(
        "/api/v1/auth/guest",
        content=b"{}",
        headers={
            "Content-Type": "application/json",
            "Content-Length": str(5 * 1024 * 1024),
        },
    )
    assert oversized.status_code == 413
    assert oversized.json()["error"]["code"] == "payload_too_large"


async def test_rate_limiting_on_auth_endpoint(client: AsyncClient) -> None:
    for _ in range(10):
        resp = await client.post("/api/v1/auth/guest", json={"preferred_lang": "en"})
        assert resp.status_code == 200
        assert "X-RateLimit-Limit" in resp.headers

    blocked = await client.post("/api/v1/auth/guest", json={"preferred_lang": "en"})
    assert blocked.status_code == 429
    assert int(blocked.headers["Retry-After"]) >= 1
    assert blocked.json()["error"]["code"] == "rate_limit_exceeded"


async def test_login_bruteforce_lockout_and_clear(pg_client: AsyncClient) -> None:
    reg = await pg_client.post(
        "/api/v1/auth/register",
        json={
            "phone": "+251911887766",
            "password": "CorrectPassword123!",
            "public_handle": "locktest_user",
        },
    )
    assert reg.status_code == 201

    # 5 failed attempts -> 401 each, then 6th triggers 429 lockout
    for _ in range(5):
        bad = await pg_client.post(
            "/api/v1/auth/login",
            json={"identifier": "+251911887766", "password": "WrongPassword!"},
        )
        assert bad.status_code == 401

    locked = await pg_client.post(
        "/api/v1/auth/login",
        json={"identifier": "+251911887766", "password": "CorrectPassword123!"},
    )
    assert locked.status_code == 429
    assert locked.json()["error"]["code"] == "login_temporarily_locked"
    assert int(locked.headers["Retry-After"]) >= 1


async def test_rate_limiting_on_verification_and_password_reset(pg_client: AsyncClient) -> None:
    # Password reset endpoint is throttled at 10 req/min/IP
    for idx in range(10):
        resp = await pg_client.post(
            "/api/v1/auth/password-reset/request",
            json={"identifier": f"nobody-{idx}@example.org"},
        )
        assert resp.status_code == 202
    blocked_reset = await pg_client.post(
        "/api/v1/auth/password-reset/request",
        json={"identifier": "nobody-overflow@example.org"},
    )
    assert blocked_reset.status_code == 429
    assert blocked_reset.json()["error"]["code"] == "rate_limit_exceeded"

    # Verification endpoints (/verification/*) are rate-limited at 10 req/min/IP
    reg = (
        await pg_client.post(
            "/api/v1/auth/register",
            json={"phone": "+251911998877", "password": "VerifyLimitPass123!"},
        )
    ).json()
    headers = {"Authorization": f"Bearer {reg['access_token']}"}
    for _ in range(10):
        v_resp = await pg_client.get("/api/v1/verification/my-applications", headers=headers)
        assert v_resp.status_code == 200
    blocked_verify = await pg_client.get("/api/v1/verification/my-applications", headers=headers)
    assert blocked_verify.status_code == 429
    assert blocked_verify.json()["error"]["code"] == "rate_limit_exceeded"
