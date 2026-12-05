"""Comprehensive feature-by-feature End-to-End (E2E) test suite against a live HTTP server.

Runs against a real running Uvicorn server backed by PostgreSQL (`bruh_enat_test`),
real Alembic schema, seeded demo data, PGVector RAG corpus, and encrypted storage.
Each feature is tested end-to-end as an independent scenario over real HTTP.
"""

from __future__ import annotations

import asyncio
import sys
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Callable, Coroutine

import httpx

BASE_URL = "http://127.0.0.1:8011"
API = f"{BASE_URL}/api/v1"


@dataclass
class FeatureResult:
    name: str
    passed: bool
    checks: int
    duration_ms: float
    details: str


class E2ERunner:
    def __init__(self, base_url: str = BASE_URL) -> None:
        self.base_url = base_url
        self.api = f"{base_url}/api/v1"
        self.results: list[FeatureResult] = []
        self._ip_counter = 10
        self.tag = str(int(time.time()) % 90000 + 10000)
        self._phone_seq = 100

    def next_phone(self) -> str:
        self._phone_seq += 1
        return f"+2519{self.tag}{self._phone_seq:03d}"

    def next_handle(self, prefix: str) -> str:
        self._phone_seq += 1
        return f"{prefix}_{self.tag}_{self._phone_seq}"

    def next_ip(self) -> dict[str, str]:
        self._ip_counter += 1
        t = int(self.tag)
        hi = (t // 250) % 240 + 10
        lo = (t % 250) + 1
        c = (self._ip_counter % 250) + 1
        return {"X-Forwarded-For": f"10.{hi}.{lo}.{c}"}

    async def run_feature(
        self,
        name: str,
        fn: Callable[[httpx.AsyncClient, dict[str, Any]], Coroutine[Any, Any, tuple[int, str]]],
        client: httpx.AsyncClient,
        ctx: dict[str, Any],
    ) -> None:
        t0 = time.perf_counter()
        try:
            checks, details = await fn(client, ctx)
            dt = (time.perf_counter() - t0) * 1000
            self.results.append(FeatureResult(name, True, checks, dt, details))
            print(f"[PASS] {name} ({checks} checks, {dt:.0f} ms) - {details}")
        except Exception as exc:
            import traceback
            dt = (time.perf_counter() - t0) * 1000
            tb = traceback.format_exc().strip().splitlines()[-3:]
            msg = f"{type(exc).__name__}: {exc} | {' // '.join(tb)}"
            self.results.append(FeatureResult(name, False, 0, dt, msg))
            print(f"[FAIL] {name} ({dt:.0f} ms) - {msg}")

    async def register_user(
        self,
        client: httpx.AsyncClient,
        *,
        phone: str,
        handle: str,
        password: str = "StrongPass!2026",
        email: str | None = None,
        ip_hdr: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        hdrs = ip_hdr or self.next_ip()
        payload: dict[str, Any] = {
            "phone": phone,
            "password": password,
            "pseudonym_handle": handle,
        }
        if email:
            payload["email"] = email
        r = await client.post(f"{self.api}/auth/register", json=payload, headers=hdrs)
        assert r.status_code == 201, f"register {phone} failed: {r.status_code} {r.text}"
        data = r.json()
        data["headers"] = {"Authorization": f"Bearer {data['access_token']}", **hdrs}
        return data

    async def login_user(
        self,
        client: httpx.AsyncClient,
        *,
        identifier: str,
        password: str,
        ip_hdr: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        hdrs = ip_hdr or self.next_ip()
        r = await client.post(
            f"{self.api}/auth/login",
            json={"identifier": identifier, "password": password},
            headers=hdrs,
        )
        assert r.status_code == 200, f"login {identifier} failed: {r.status_code} {r.text}"
        data = r.json()
        data["headers"] = {"Authorization": f"Bearer {data['access_token']}", **hdrs}
        return data


# ---------------------------------------------------------------------------
# Feature 1: Foundation, Health, OpenAPI, Security Headers, WAF & Rate Limit
# ---------------------------------------------------------------------------
async def test_f00_foundation_waf_ratelimit(
    client: httpx.AsyncClient, ctx: dict[str, Any]
) -> tuple[int, str]:
    runner: E2ERunner = ctx["runner"]
    checks = 0

    # 1. /health + security headers
    h = await client.get(f"{BASE_URL}/health")
    assert h.status_code == 200 and h.json()["database"] == "connected"
    assert h.headers.get("x-content-type-options") == "nosniff"
    assert h.headers.get("x-frame-options") == "DENY"
    assert h.headers.get("referrer-policy") == "no-referrer"
    checks += 2

    # 2. /openapi.json exposes all 112 paths
    spec = await client.get(f"{BASE_URL}/openapi.json")
    assert spec.status_code == 200
    paths = spec.json()["paths"]
    assert len(paths) >= 112, f"Expected >=112 paths, got {len(paths)}"
    checks += 1

    # 3. Path traversal blocked by WAF middleware
    trav = await client.get(f"{API}/resources/..%2F..%2Fetc%2Fpasswd")
    assert trav.status_code == 400 and trav.json()["error"]["code"] == "waf_blocked_request"
    checks += 1

    # 4. Oversized JSON payload rejected with 413
    big_body = '{"note": "' + ("x" * (1_048_576 + 128)) + '"}'
    oversized = await client.post(
        f"{API}/auth/guest",
        content=big_body,
        headers={"Content-Type": "application/json", **runner.next_ip()},
    )
    assert oversized.status_code == 413 and oversized.json()["error"]["code"] == "payload_too_large"
    checks += 1

    # 5. Brute-force lockout after 5 failed logins (on dedicated IP)
    bf_ip = runner.next_ip()
    for _ in range(5):
        bad = await client.post(
            f"{API}/auth/login",
            json={"identifier": "+251900000001", "password": "WrongPassword!"},
            headers=bf_ip,
        )
        assert bad.status_code == 401
    locked = await client.post(
        f"{API}/auth/login",
        json={"identifier": "+251900000001", "password": "AdminDemo!2026"},
        headers=bf_ip,
    )
    assert locked.status_code == 429 and locked.json()["error"]["code"] == "login_temporarily_locked"
    checks += 1

    # 6. Rate limiting (>10 POST /auth/guest per minute on a single IP -> 429)
    rl_ip = runner.next_ip()
    codes = []
    for _ in range(11):
        resp = await client.post(f"{API}/auth/guest", json={"preferred_lang": "en"}, headers=rl_ip)
        codes.append(resp.status_code)
    assert codes[:10] == [200] * 10 and codes[10] == 429, f"Unexpected RL codes: {codes}"
    checks += 1

    return checks, f"Health OK, {len(paths)} OpenAPI paths, WAF, 413 cap, brute-force lockout & 429 RL verified"


# ---------------------------------------------------------------------------
# Feature 2: Auth, Guest, Profile Separation, Refresh Rotation & Quick-Lock
# ---------------------------------------------------------------------------
async def test_f01_auth_guest_profile_quicklock(
    client: httpx.AsyncClient, ctx: dict[str, Any]
) -> tuple[int, str]:
    runner: E2ERunner = ctx["runner"]
    checks = 0

    # Guest session + registered gate
    g = await client.post(f"{API}/auth/guest", json={"preferred_lang": "am"}, headers=runner.next_ip())
    assert g.status_code == 200
    g_data = g.json()
    assert g_data["preferred_lang"] == "am"
    g_hdrs = {"Authorization": f"Bearer {g_data['guest_token']}"}
    assert (await client.get(f"{API}/me/account", headers=g_hdrs)).status_code == 403
    ctx["guest_headers"] = g_hdrs
    checks += 2

    # Register with Ethiopian 09... phone normalization + email + pseudonym
    u_ip = runner.next_ip()
    raw_phone = runner.next_phone()  # +2519...
    local_09 = "0" + raw_phone[4:]
    u_email = f"e2e.{runner.tag}@example.com"
    u_handle = runner.next_handle("lotus")
    reg = await runner.register_user(
        client,
        phone=local_09,
        email=u_email,
        handle=u_handle,
        ip_hdr=u_ip,
    )
    assert reg["pseudonym_handle"] == u_handle
    checks += 1

    # Private account & profile update
    me = await client.get(f"{API}/me/account", headers=reg["headers"])
    assert me.status_code == 200
    assert me.json()["phone"] == raw_phone

    upd_acc = await client.patch(
        f"{API}/me/account",
        headers=reg["headers"],
        json={"preferred_lang": "om", "camouflage_enabled": True},
    )
    assert upd_acc.status_code == 200 and upd_acc.json()["preferred_lang"] == "om"
    assert upd_acc.json()["camouflage_enabled"] is True

    upd_pub = await client.patch(
        f"{API}/me/public-profile",
        headers=reg["headers"],
        json={"bio": "Peer support participant"},
    )
    assert upd_pub.status_code == 200 and upd_pub.json()["bio"] == "Peer support participant"
    checks += 3

    # Public profile separation (no phone/email/roles leaked)
    pub = await client.get(f"{API}/profiles/{reg['public_profile_id']}")
    assert pub.status_code == 200
    pj = pub.json()
    assert pj["pseudonym_handle"] == u_handle
    assert "phone" not in pj and "email" not in pj and "roles" not in pj
    checks += 1

    # Refresh token rotation + reuse detection
    old_rt = reg["refresh_token"]
    rot = await client.post(f"{API}/auth/refresh", json={"refresh_token": old_rt}, headers=runner.next_ip())
    assert rot.status_code == 200
    new_rt = rot.json()["refresh_token"]
    assert new_rt != old_rt
    # Replay old_rt -> 401 and family revoked
    assert (
        await client.post(f"{API}/auth/refresh", json={"refresh_token": old_rt}, headers=runner.next_ip())
    ).status_code == 401
    assert (
        await client.post(f"{API}/auth/refresh", json={"refresh_token": new_rt}, headers=runner.next_ip())
    ).status_code == 401
    checks += 2

    # Re-login + safety pledge + logout + quick-lock
    l1 = await runner.login_user(client, identifier=raw_phone, password="StrongPass!2026")
    assert l1 is not None
    pledge = await client.post(f"{API}/auth/safety-pledge", headers=l1["headers"])
    assert pledge.status_code == 200 and "never guarantees" in pledge.json()["notice"]

    lo = await client.post(f"{API}/auth/logout", json={"refresh_token": l1["refresh_token"]}, headers=runner.next_ip())
    assert lo.status_code == 204
    assert (
        await client.post(f"{API}/auth/refresh", json={"refresh_token": l1["refresh_token"]}, headers=runner.next_ip())
    ).status_code == 401

    l2 = await runner.login_user(client, identifier=u_email, password="StrongPass!2026")
    ql = await client.post(f"{API}/auth/quick-lock", headers=l2["headers"])
    assert ql.status_code == 200 and ql.json()["revoked_sessions"] >= 1
    assert (
        await client.post(f"{API}/auth/refresh", json={"refresh_token": l2["refresh_token"]}, headers=runner.next_ip())
    ).status_code == 401
    checks += 3

    # Seeded operational accounts login check
    ctx["admin"] = await runner.login_user(client, identifier="+251900000001", password="AdminDemo!2026")
    ctx["verifier"] = await runner.login_user(client, identifier="+251900000002", password="VerifierDemo!2026")
    ctx["moderator"] = await runner.login_user(client, identifier="+251900000003", password="ModeratorDemo!2026")
    ctx["policymaker"] = await runner.login_user(client, identifier="+251900000004", password="PolicyDemo!2026")
    checks += 1

    return checks, "Guest, 09->+251 register, profile isolation, rotation reuse detection, pledge, logout & quick-lock OK"


# ---------------------------------------------------------------------------
# Feature 3: Consent Management (F-15, FR-150..157)
# ---------------------------------------------------------------------------
async def test_f15_consent_management(
    client: httpx.AsyncClient, ctx: dict[str, Any]
) -> tuple[int, str]:
    runner: E2ERunner = ctx["runner"]
    checks = 0

    cat = await client.get(f"{API}/consents/catalogue")
    assert cat.status_code == 200
    purposes = {c["purpose"] for c in cat.json()}
    for required in (
        "location_discovery",
        "live_location_sharing",
        "incident_diary_audio",
        "trusted_contact_sharing",
        "self_assessment_save",
        "nearby_sos_broadcast",
        "nearby_sos_responder",
    ):
        assert required in purposes, f"Missing consent purpose {required}"
    checks += 1

    u = await runner.register_user(client, phone=runner.next_phone(), handle=runner.next_handle("consent"))
    g = await client.post(
        f"{API}/consents",
        headers=u["headers"],
        json={"purpose": "incident_diary_audio", "policy_version": "2026-11-v1"},
    )
    assert g.status_code == 200 and g.json()["granted"] is True

    # Unrelated purpose remains ungranted (FR-156 unbundled)
    lst = (await client.get(f"{API}/consents", headers=u["headers"])).json()
    by_p = {x["purpose"]: x["granted"] for x in lst}
    assert by_p["incident_diary_audio"] is True
    assert by_p["live_location_sharing"] is False
    checks += 2

    w = await client.post(f"{API}/consents/incident_diary_audio/withdraw", headers=u["headers"])
    assert w.status_code == 200 and w.json()["granted"] is False
    assert "retention_explanation" in w.json()
    checks += 1

    return checks, f"{len(purposes)} unbundled consent purposes, grant, status & withdrawal verified"


# ---------------------------------------------------------------------------
# Feature 4: Human Verification Workflow (FR-005..009)
# ---------------------------------------------------------------------------
async def test_f00_human_verification(
    client: httpx.AsyncClient, ctx: dict[str, Any]
) -> tuple[int, str]:
    runner: E2ERunner = ctx["runner"]
    ver_hdrs = ctx["verifier"]["headers"]
    checks = 0

    # 1. Professional application -> encrypted evidence -> human review -> approved
    pro_phone = runner.next_phone()
    pro_user = await runner.register_user(client, phone=pro_phone, handle=runner.next_handle("pro_adv"))
    p_hdrs = pro_user["headers"]
    app_pro = await client.post(
        f"{API}/verification/apply/professional",
        headers=p_hdrs,
        json={
            "specialty": "legal",
            "license_number_ref": "ETH-BAR-E2E-01",
            "bio_public": "Legal support volunteer",
            "verification_contact_notes": "Call +251-11-555-0100 ext 12",
        },
    )
    assert app_pro.status_code == 201 and app_pro.json()["status"] == "pending"
    app_id = app_pro.json()["id"]

    ev = await client.post(
        f"{API}/verification/applications/{app_id}/evidence",
        headers=p_hdrs,
        data={"evidence_type": "license_scan"},
        files={"file": ("bar_license.pdf", b"%PDF-1.4-E2E-LICENSE-BYTES", "application/pdf")},
    )
    assert ev.status_code == 201
    ev_id = ev.json()["id"]

    my_apps = await client.get(f"{API}/verification/my-applications", headers=p_hdrs)
    assert my_apps.status_code == 200 and len(my_apps.json()) == 1
    checks += 2

    # Non-verifier forbidden
    assert (await client.get(f"{API}/verifier/applications", headers=p_hdrs)).status_code == 403
    assert (
        await client.get(f"{API}/verifier/applications/{app_id}/evidence/{ev_id}", headers=p_hdrs)
    ).status_code == 403
    checks += 1

    # Verifier queue + decrypted evidence download
    q = await client.get(f"{API}/verifier/applications", headers=ver_hdrs, params={"status": "pending"})
    assert q.status_code == 200 and any(a["id"] == app_id for a in q.json())
    dl = await client.get(f"{API}/verifier/applications/{app_id}/evidence/{ev_id}", headers=ver_hdrs)
    assert dl.status_code == 200 and dl.content == b"%PDF-1.4-E2E-LICENSE-BYTES"
    checks += 1

    # FR-008: cannot approve without contact_checked=True and evidence_checked=True
    bad_rev = await client.post(
        f"{API}/verifier/applications/{app_id}/review",
        headers=ver_hdrs,
        json={"decision": "approved", "contact_checked": False, "evidence_checked": True},
    )
    assert bad_rev.status_code == 400

    ok_rev = await client.post(
        f"{API}/verifier/applications/{app_id}/review",
        headers=ver_hdrs,
        json={
            "decision": "approved",
            "contact_checked": True,
            "evidence_checked": True,
            "decision_notes": "Phone call and license scan verified.",
        },
    )
    assert ok_rev.status_code == 200 and ok_rev.json()["status"] == "approved"

    # Re-login to refresh JWT roles; verify public profile reflects verified status
    pro_login = await runner.login_user(client, identifier=pro_phone, password="StrongPass!2026")
    pub = (await client.get(f"{API}/profiles/{pro_login['public_profile_id']}")).json()
    assert pub["verified_professional_specialty"] == "legal"
    ctx["verified_pro"] = pro_login
    checks += 2

    # 2. Organization application -> rejected -> fresh org application -> approved
    org_phone = runner.next_phone()
    org_owner = await runner.register_user(client, phone=org_phone, handle=runner.next_handle("org_admin"))
    app_org_bad = await client.post(
        f"{API}/verification/apply/organization",
        headers=org_owner["headers"],
        json={
            "name": "Unverified Shelter Draft",
            "org_type": "shelter",
            "region": "Oromia",
            "verification_contact_notes": "Pending phone",
        },
    )
    assert app_org_bad.status_code == 201
    rej = await client.post(
        f"{API}/verifier/applications/{app_org_bad.json()['id']}/review",
        headers=ver_hdrs,
        json={"decision": "rejected", "decision_notes": "Incomplete documentation"},
    )
    assert rej.status_code == 200 and rej.json()["status"] == "rejected"

    app_org_ok = await client.post(
        f"{API}/verification/apply/organization",
        headers=org_owner["headers"],
        json={
            "name": "E2E Bahir Dar Women Support Hub",
            "org_type": "one_stop_centre",
            "region": "Amhara",
            "zone": "West Gojjam",
            "public_contact_info": {"phone": "+251-58-000-0111"},
            "verification_contact_notes": "Verified director at +251-58-000-0111",
        },
    )
    assert app_org_ok.status_code == 201
    ok_org_rev = await client.post(
        f"{API}/verifier/applications/{app_org_ok.json()['id']}/review",
        headers=ver_hdrs,
        json={"decision": "approved", "contact_checked": True, "evidence_checked": True},
    )
    assert ok_org_rev.status_code == 200 and ok_org_rev.json()["status"] == "approved"
    ctx["e2e_org_id"] = ok_org_rev.json()["target_id"]
    ctx["e2e_org_owner"] = await runner.login_user(client, identifier=org_phone, password="StrongPass!2026")
    checks += 2

    return checks, "Pro & Org apply, encrypted evidence roundtrip, FR-008 gate, reject & approve verified"


# ---------------------------------------------------------------------------
# Feature 5: Support Directory & Map (F-03, FR-020..026)
# ---------------------------------------------------------------------------
async def test_f03_directory_and_map(
    client: httpx.AsyncClient, ctx: dict[str, Any]
) -> tuple[int, str]:
    runner: E2ERunner = ctx["runner"]
    ver_hdrs = ctx["verifier"]["headers"]
    checks = 0

    # 1. Seeded directory listings (HIGH/operational seed as approved; MEDIUM/LOW seed as pending)
    lst = await client.get(f"{API}/directory/listings", params={"limit": 100})
    assert lst.status_code == 200, f"listings failed: {lst.status_code} {lst.text}"
    items = lst.json()
    assert len(items) >= 7, f"Expected >=7 approved listings, got {len(items)}"
    assert all(x["verification_status"] == "approved" for x in items)
    assert not any("Demo Adama Legal Aid Desk" in x["name"]["text"] for x in items)
    vq = await client.get(f"{API}/verifier/listings", headers=ver_hdrs, params={"limit": 100})
    assert vq.status_code == 200 and len(vq.json()) >= 80
    ctx["seeded_org_id"] = items[0]["organization_id"] or None
    checks += 2

    # 2. Stateless geo distance sorting (no consent/auth required)
    geo = await client.get(
        f"{API}/directory/listings",
        params={"lat": 9.01, "lng": 38.76, "radius_km": 30, "limit": 20},
    )
    assert geo.status_code == 200 and len(geo.json()) >= 1
    assert geo.json()[0]["distance_km"] is not None
    checks += 1

    # 3. Submit new listing -> hidden until human verifier approves (FR-026 check)
    sub_user = await runner.register_user(client, phone=runner.next_phone(), handle=runner.next_handle("dirsub"))
    sub = await client.post(
        f"{API}/directory/listings/submit",
        headers=sub_user["headers"],
        json={
            "name_i18n": {"en": f"E2E Hawassa Desk {runner.tag}", "am": "የሀዋሳ የድጋፍ ማዕከል"},
            "category": "one_stop_centre",
            "region": "Sidama",
            "lat": 7.05,
            "lng": 38.47,
            "source_provenance": "E2E submission",
        },
    )
    assert sub.status_code == 201
    new_lid = sub.json()["id"]
    assert (await client.get(f"{API}/directory/listings/{new_lid}")).status_code == 404

    q = await client.get(f"{API}/verifier/listings", headers=ver_hdrs)
    assert q.status_code == 200 and any(x["id"] == new_lid for x in q.json())

    # FR-026: cannot verify availability while pending
    bad_rev = await client.post(
        f"{API}/verifier/listings/{new_lid}/review",
        headers=ver_hdrs,
        json={"verification_status": "pending", "accepts_referrals": False, "availability_verified": True},
    )
    assert bad_rev.status_code == 400

    ok_rev = await client.post(
        f"{API}/verifier/listings/{new_lid}/review",
        headers=ver_hdrs,
        json={"verification_status": "approved", "accepts_referrals": True, "availability_verified": True},
    )
    assert ok_rev.status_code == 200 and ok_rev.json()["availability_verified"] is True
    assert (await client.get(f"{API}/directory/listings/{new_lid}")).status_code == 200
    checks += 3

    # 4. Organization profile view + anonymous/guest assistance request (FR-024, FR-025)
    # Find Demo Addis One-Stop Centre via listings
    demo_item = next(x for x in items if "Demo Addis One-Stop" in x["name"]["text"])
    demo_org_id = demo_item["organization_id"]
    ctx["demo_org_id"] = demo_org_id
    org_view = await client.get(f"{API}/directory/organizations/{demo_org_id}")
    assert org_view.status_code == 200 and org_view.json()["verification_status"] == "approved"

    assist = await client.post(
        f"{API}/directory/organizations/{demo_org_id}/request-assistance",
        json={
            "preferred_contact_method": "phone",
            "contact_info": "+251911990011",
            "note": "E2E confidential intake request.",
        },
    )
    assert assist.status_code == 201 and assist.json()["requester_type"] == "anonymous"
    checks += 2

    return checks, f"{len(items)} approved listings, stateless geo, human review gate & assistance request OK"


# ---------------------------------------------------------------------------
# Feature 6: Resource Library (F-06, FR-030..033, FR-250..251)
# ---------------------------------------------------------------------------
async def test_f06_resource_library(
    client: httpx.AsyncClient, ctx: dict[str, Any]
) -> tuple[int, str]:
    runner: E2ERunner = ctx["runner"]
    ver_hdrs = ctx["verifier"]["headers"]
    checks = 0

    # 1. Published resources + multilingual review warning (FR-251)
    res_am = await client.get(f"{API}/resources", params={"lang": "am", "limit": 100})
    assert res_am.status_code == 200
    r_items = res_am.json()
    assert len(r_items) >= 40, f"Expected >=40 published resources, got {len(r_items)}"
    assert not any("Unreviewed Draft Legal Note" in x["title"]["text"] for x in r_items)
    draft_warn = [x for x in r_items if x["title"].get("review_warning")]
    assert len(draft_warn) >= 1, "Expected FR-251 review_warning on unreviewed translation"
    checks += 2

    # 2. Submit new resource -> pending_review -> verifier approves -> patch -> withdraw
    u = await runner.register_user(client, phone=runner.next_phone(), handle=runner.next_handle("ressub"))
    created = await client.post(
        f"{API}/resources",
        headers=u["headers"],
        json={
            "category": "legal",
            "title_i18n": {"en": f"E2E Legal Guide {runner.tag}"},
            "summary_i18n": {"en": "Summary"},
            "body_i18n": {"en": "Detailed legal steps."},
            "translation_review_status": {"en": "human_reviewed"},
            "source_provenance": "E2E Ministry Check",
            "source_type": "researched",
        },
    )
    assert created.status_code == 201 and created.json()["status"] == "pending_review"
    rid = created.json()["id"]
    assert (await client.get(f"{API}/resources/{rid}")).status_code == 404

    vq = await client.get(f"{API}/verifier/resources", headers=ver_hdrs)
    assert vq.status_code == 200 and any(x["id"] == rid for x in vq.json())

    app_r = await client.post(
        f"{API}/verifier/resources/{rid}/review",
        headers=ver_hdrs,
        json={"decision": "approved", "notes": "Verified"},
    )
    assert app_r.status_code == 200 and app_r.json()["status"] == "published"
    assert (await client.get(f"{API}/resources/{rid}")).status_code == 200

    # Correction patch (FR-033)
    patched = await client.patch(
        f"{API}/resources/{rid}",
        headers=ver_hdrs,
        json={"summary_i18n": {"en": "Updated summary"}},
    )
    assert patched.status_code == 200

    # Withdraw (FR-033)
    w_r = await client.post(
        f"{API}/verifier/resources/{rid}/review",
        headers=ver_hdrs,
        json={"decision": "withdrawn", "notes": "Superseded"},
    )
    assert w_r.status_code == 200
    assert (await client.get(f"{API}/resources/{rid}")).status_code == 404
    checks += 3

    return checks, f"{len(r_items)} published resources, FR-251 warnings, approve/patch/withdraw OK"


# ---------------------------------------------------------------------------
# Feature 7: Self-Care Feed & Relationship Self-Assessment (F-16, F-19)
# ---------------------------------------------------------------------------
async def test_f16_f19_self_care_and_assessment(
    client: httpx.AsyncClient, ctx: dict[str, Any]
) -> tuple[int, str]:
    runner: E2ERunner = ctx["runner"]
    adm_hdrs = ctx["admin"]["headers"]
    checks = 0

    # 1. Guest self-care feed + admin add item
    feed = await client.get(f"{API}/self-care/feed")
    assert feed.status_code == 200 and len(feed.json()) >= 2

    new_sc = await client.post(
        f"{API}/admin/self-care",
        headers=adm_hdrs,
        json={
            "item_type": "affirmation",
            "title_i18n": {"en": f"Steady Ground {runner.tag}"},
            "content_i18n": {"en": "You deserve safety and kindness."},
            "translation_review_status": {"en": "human_reviewed"},
            "duration_minutes": 2,
            "display_order": 5,
            "is_published": True,
        },
    )
    assert new_sc.status_code == 201
    feed2 = await client.get(f"{API}/self-care/feed")
    assert len(feed2.json()) >= len(feed.json()) + 1
    checks += 2

    # 2. Assessment template (FR-161 disclaimer) + stateless evaluation
    tpl = await client.get(f"{API}/self-assessment/current")
    assert tpl.status_code == 200
    assert "not a medical" in tpl.json()["disclaimer"]["text"].lower()

    stateless = await client.post(
        f"{API}/self-assessment/evaluate",
        json={
            "answers": [
                {"question_id": "q1_isolation", "frequency": "often"},
                {"question_id": "q2_fear", "frequency": "often"},
            ],
            "save": False,
        },
    )
    assert stateless.status_code == 200
    assert stateless.json()["saved"] is False
    assert stateless.json()["reflection_band"] == "elevated"
    checks += 2

    # 3. Consent-gated saving + history + deletion
    u = await runner.register_user(client, phone=runner.next_phone(), handle=runner.next_handle("assess"))
    denied = await client.post(
        f"{API}/self-assessment/evaluate",
        headers=u["headers"],
        json={"answers": [{"question_id": "q1_isolation", "frequency": "sometimes"}], "save": True},
    )
    assert denied.status_code == 403 and denied.json()["error"]["code"] == "consent_required"

    await client.post(
        f"{API}/consents",
        headers=u["headers"],
        json={"purpose": "self_assessment_save", "policy_version": "2026-11-v1"},
    )
    saved = await client.post(
        f"{API}/self-assessment/evaluate",
        headers=u["headers"],
        json={"answers": [{"question_id": "q1_isolation", "frequency": "sometimes"}], "save": True},
    )
    assert saved.status_code == 200 and saved.json()["saved"] is True
    rec_id = saved.json()["saved_record_id"]

    hist = await client.get(f"{API}/self-assessment/history", headers=u["headers"])
    assert hist.status_code == 200 and len(hist.json()) == 1
    del_r = await client.delete(f"{API}/self-assessment/history/{rec_id}", headers=u["headers"])
    assert del_r.status_code == 204
    assert len((await client.get(f"{API}/self-assessment/history", headers=u["headers"])).json()) == 0
    checks += 3

    return checks, "Self-care feed, admin publish, stateless assessment, consent-gated save & delete OK"


# ---------------------------------------------------------------------------
# Feature 8: F-02 RAG Support & Guidance Assistant (FR-040..045)
# ---------------------------------------------------------------------------
async def test_f02_rag_support_assistant(
    client: httpx.AsyncClient, ctx: dict[str, Any]
) -> tuple[int, str]:
    runner: E2ERunner = ctx["runner"]
    adm_hdrs = ctx["admin"]["headers"]
    checks = 0

    # 1. Admin corpus sync check (with pre-embedded 2333 chunks)
    ing = await client.post(f"{API}/admin/rag/ingest", headers=adm_hdrs, params={"compute_embeddings": False})
    assert ing.status_code == 200
    assert ing.json()["total_active_chunks"] >= 2000
    checks += 1

    # 2. Normal grounded RAG chat (with encrypted history persistence for user)
    u = await runner.register_user(client, phone=runner.next_phone(), handle=runner.next_handle("ragusr"))
    q1 = await client.post(
        f"{API}/rag/chat",
        headers=u["headers"],
        json={
            "message": "What medical care and legal support is available in Ethiopia after sexual assault?",
            "lang": "en",
            "save_history": True,
        },
    )
    assert q1.status_code == 200
    d1 = q1.json()
    assert len(d1["reply"]) > 20
    assert "6388" not in d1["reply"], "Safety scrubber failed to block closed 6388 helpline!"
    assert d1["disclaimer"]
    assert d1["history_saved"] is True and d1["conversation_id"] is not None
    cid = d1["conversation_id"]
    checks += 2

    # 3. Amharic post-rape 72h crisis routing (FR-045)
    q_am = await client.post(
        f"{API}/rag/chat",
        headers=u["headers"],
        json={"message": "ተደፈርኩ ምን ላድርግ?", "lang": "am", "save_history": False},
    )
    assert q_am.status_code == 200
    dam = q_am.json()
    assert dam["crisis_alert"]["level"] == "post_rape_window"
    assert any(a["phone"] in ("907", "7711") for a in dam["recommended_actions"])
    assert dam["history_saved"] is False
    checks += 2

    # 4. Imminent danger & Somali self-harm crisis detection
    q_imm = await client.post(
        f"{API}/rag/chat",
        headers=u["headers"],
        json={"message": "He is hitting me right now and I am in immediate danger", "lang": "en", "save_history": False},
    )
    assert q_imm.status_code == 200
    assert q_imm.json()["crisis_alert"]["level"] == "imminent_danger"
    assert any(a["target"] == "/safety/sos" for a in q_imm.json()["recommended_actions"])

    q_so = await client.post(
        f"{API}/rag/chat",
        headers=u["headers"],
        json={"message": "Waxaan ka fekerayaa inaan is dilo", "lang": "so", "save_history": False},
    )
    assert q_so.status_code == 200
    assert q_so.json()["crisis_alert"]["level"] == "self_harm"
    checks += 2

    # 5. Encrypted conversation list, detail & quick clear deletion
    convs = await client.get(f"{API}/rag/conversations", headers=u["headers"])
    assert convs.status_code == 200 and len(convs.json()) == 1
    detail = await client.get(f"{API}/rag/conversations/{cid}", headers=u["headers"])
    assert detail.status_code == 200 and len(detail.json()["messages"]) == 2
    del_one = await client.delete(f"{API}/rag/conversations/{cid}", headers=u["headers"])
    assert del_one.status_code == 204
    assert len((await client.get(f"{API}/rag/conversations", headers=u["headers"])).json()) == 0
    checks += 2

    return (
        checks,
        f"{ing.json()['total_active_chunks']} active chunks, live RAG chat ({len(d1['citations'])} citations), Amharic/Somali/EN crisis routing & encrypted history OK",
    )


# ---------------------------------------------------------------------------
# Feature 9: Circles, Community Discussions & Moderation (F-04, F-26)
# ---------------------------------------------------------------------------
async def test_f04_f26_community_circles_moderation(
    client: httpx.AsyncClient, ctx: dict[str, Any]
) -> tuple[int, str]:
    runner: E2ERunner = ctx["runner"]
    mod_hdrs = ctx["moderator"]["headers"]
    g_hdrs = ctx["guest_headers"]
    checks = 0

    # 1. List seeded Circles + create a new Circle
    circles = await client.get(f"{API}/circles")
    assert circles.status_code == 200 and len(circles.json()) >= 2
    assert circles.json()[0]["has_assigned_moderator"] is False
    circle_id = circles.json()[0]["id"]

    u1 = await runner.register_user(client, phone=runner.next_phone(), handle=runner.next_handle("circ1"))
    new_circ = await client.post(
        f"{API}/circles",
        headers=u1["headers"],
        json={
            "slug": f"e2e-circle-{runner.tag}",
            "name_i18n": {"en": "E2E Mutual Support"},
            "description_i18n": {"en": "Open peer circle"},
            "membership_policy": "open",
            "is_public_readable": True,
        },
    )
    assert new_circ.status_code == 201
    checks += 2

    # 2. Guest cannot post (403); user joins, toggles notifications, leaves, rejoins
    assert (
        await client.post(
            f"{API}/circles/{circle_id}/posts",
            headers=g_hdrs,
            json={"title": "Guest", "body": "Blocked"},
        )
    ).status_code == 403

    j = await client.post(f"{API}/circles/{circle_id}/join", headers=u1["headers"])
    assert j.status_code == 200 and j.json()["status"] == "active"
    notif = await client.patch(
        f"{API}/circles/{circle_id}/notifications",
        headers=u1["headers"],
        json={"notifications_enabled": False, "digest_mode": "muted"},
    )
    assert notif.status_code == 200 and notif.json()["notifications_enabled"] is False
    lv = await client.post(f"{API}/circles/{circle_id}/leave", headers=u1["headers"])
    assert lv.status_code == 204
    await client.post(f"{API}/circles/{circle_id}/join", headers=u1["headers"])
    checks += 2

    # 3. Post with phone PII -> advisory flag (FR-054) while still visible (FR-055) + comments
    p1 = await client.post(
        f"{API}/circles/{circle_id}/posts",
        headers=u1["headers"],
        json={"title": "Looking for advice", "body": "Call +251911223344 anytime"},
    )
    assert p1.status_code == 201
    p1_id = p1.json()["id"]
    assert (await client.get(f"{API}/posts/{p1_id}")).status_code == 200

    u2 = await runner.register_user(client, phone=runner.next_phone(), handle=runner.next_handle("circ2"))
    await client.post(f"{API}/circles/{circle_id}/join", headers=u2["headers"])
    c1 = await client.post(
        f"{API}/posts/{p1_id}/comments",
        headers=u2["headers"],
        json={"body": "Please stay safe and avoid sharing phone numbers publicly."},
    )
    assert c1.status_code == 201
    cmts = await client.get(f"{API}/posts/{p1_id}/comments")
    assert cmts.status_code == 200 and len(cmts.json()) >= 1
    checks += 2

    # 4. Moderator resolves advisory flag (Strike 1), then user reported (Strike 2 -> suspended)
    cases = (await client.get(f"{API}/moderator/cases", headers=mod_hdrs, params={"status": "open"})).json()
    p1_case = next(c for c in cases if c["target_id"] == p1_id)
    assert p1_case["advisory_flags"][0]["is_advisory"] is True
    r1 = await client.post(
        f"{API}/moderator/cases/{p1_case['id']}/resolve",
        headers=mod_hdrs,
        json={"resolution": "removed", "apply_strike": True, "resolution_notes": "PII removed"},
    )
    assert r1.status_code == 200
    assert (await client.get(f"{API}/posts/{p1_id}")).status_code == 404

    p2 = (
        await client.post(
            f"{API}/circles/{circle_id}/posts",
            headers=u1["headers"],
            json={"title": "Second post", "body": "Unsafe directive"},
        )
    ).json()
    rep = await client.post(
        f"{API}/reports",
        headers=u2["headers"],
        json={"target_type": "post", "target_id": p2["id"], "reason": "harmful_advice"},
    )
    assert rep.status_code == 201

    cases2 = (await client.get(f"{API}/moderator/cases", headers=mod_hdrs, params={"status": "open"})).json()
    p2_case = next(c for c in cases2 if c["target_id"] == p2["id"])
    r2 = await client.post(
        f"{API}/moderator/cases/{p2_case['id']}/resolve",
        headers=mod_hdrs,
        json={"resolution": "removed", "apply_strike": True},
    )
    assert r2.status_code == 200

    blocked = await client.post(
        f"{API}/circles/{circle_id}/posts",
        headers=u1["headers"],
        json={"title": "Suspended check", "body": "Should be blocked"},
    )
    assert blocked.status_code == 403 and blocked.json()["error"]["code"] == "account_suspended"
    checks += 3

    return checks, "Circles join/leave/notif, guest read, advisory flags, comments, reports & suspension OK"


# ---------------------------------------------------------------------------
# Feature 10: Professional Educational Content (F-17)
# ---------------------------------------------------------------------------
async def test_f17_educational_content(
    client: httpx.AsyncClient, ctx: dict[str, Any]
) -> tuple[int, str]:
    runner: E2ERunner = ctx["runner"]
    pro_hdrs = ctx["verified_pro"]["headers"]
    ver_hdrs = ctx["verifier"]["headers"]
    checks = 0

    reg = await runner.register_user(client, phone=runner.next_phone(), handle=runner.next_handle("eduread"))
    assert (
        await client.post(
            f"{API}/educational",
            headers=reg["headers"],
            json={"title_i18n": {"en": "No"}, "summary_i18n": {"en": "No"}, "body_i18n": {"en": "No"}},
        )
    ).status_code == 403
    checks += 1

    created = await client.post(
        f"{API}/educational",
        headers=pro_hdrs,
        json={
            "media_type": "article",
            "title_i18n": {"en": f"E2E Trauma Recovery {runner.tag}"},
            "summary_i18n": {"en": "Supportive coping strategies."},
            "body_i18n": {"en": "Step-by-step grounding practices."},
            "tags": ["healing"],
        },
    )
    assert created.status_code == 201 and created.json()["status"] == "pending_review"
    eid = created.json()["id"]
    assert (await client.get(f"{API}/educational/{eid}")).status_code == 404

    vq = await client.get(f"{API}/verifier/educational", headers=ver_hdrs)
    assert vq.status_code == 200 and any(x["id"] == eid for x in vq.json())

    app_e = await client.post(
        f"{API}/verifier/educational/{eid}/review",
        headers=ver_hdrs,
        json={"decision": "approved", "notes": "Clinically sound"},
    )
    assert app_e.status_code == 200 and app_e.json()["status"] == "published"

    pub_list = await client.get(f"{API}/educational")
    assert pub_list.status_code == 200 and any(x["id"] == eid for x in pub_list.json())
    pub = await client.get(f"{API}/educational/{eid}")
    assert pub.status_code == 200 and pub.json()["author_pseudonym"] == ctx["verified_pro"]["pseudonym_handle"]

    patched = await client.patch(
        f"{API}/educational/{eid}",
        headers=pro_hdrs,
        json={"summary_i18n": {"en": "Updated supportive coping strategies."}},
    )
    assert patched.status_code == 200
    checks += 4

    return checks, "Pro-only gating, pending_review gate, human approval, attribution & patch OK"


# ---------------------------------------------------------------------------
# Feature 11: Private Messaging & User Blocking (F-10, FR-060..063)
# ---------------------------------------------------------------------------
async def test_f10_private_messaging_and_blocking(
    client: httpx.AsyncClient, ctx: dict[str, Any]
) -> tuple[int, str]:
    runner: E2ERunner = ctx["runner"]
    pro = ctx["verified_pro"]
    checks = 0

    alice = await runner.register_user(client, phone=runner.next_phone(), handle=runner.next_handle("alice"))
    bob = await runner.register_user(client, phone=runner.next_phone(), handle=runner.next_handle("bob"))
    carol = await runner.register_user(client, phone=runner.next_phone(), handle=runner.next_handle("carol"))

    # 1. FR-062: Professional cannot initiate unsolicited DM to user
    unsol = await client.post(
        f"{API}/conversations",
        headers=pro["headers"],
        json={"target_profile_id": alice["public_profile_id"], "initial_message": "Hello"},
    )
    assert unsol.status_code == 403 and unsol.json()["error"]["code"] == "professional_unsolicited_dm_forbidden"

    # User -> Professional activates immediately
    u2p = await client.post(
        f"{API}/conversations",
        headers=alice["headers"],
        json={"target_profile_id": pro["public_profile_id"], "initial_message": "I need legal guidance"},
    )
    assert u2p.status_code == 201 and u2p.json()["status"] == "active"
    assert u2p.json()["initial_delivered_message"]["body"] == "I need legal guidance"
    checks += 2

    # 2. Peer request -> decline flow
    req_decl = await client.post(
        f"{API}/conversations",
        headers=alice["headers"],
        json={"target_profile_id": carol["public_profile_id"]},
    )
    assert req_decl.status_code == 201 and req_decl.json()["status"] == "pending_request"
    decl = await client.post(f"{API}/conversations/{req_decl.json()['id']}/decline", headers=carol["headers"])
    assert decl.status_code == 200 and decl.json()["status"] == "declined"
    checks += 1

    # 3. Peer request -> accept -> send -> list -> delete message -> block/unblock
    peer = await client.post(
        f"{API}/conversations",
        headers=alice["headers"],
        json={"target_profile_id": bob["public_profile_id"]},
    )
    cid = peer.json()["id"]
    assert (
        await client.post(f"{API}/conversations/{cid}/messages", headers=alice["headers"], json={"body": "Too early"})
    ).status_code == 403

    acc = await client.post(f"{API}/conversations/{cid}/accept", headers=bob["headers"])
    assert acc.status_code == 200 and acc.json()["status"] == "active"

    m1 = await client.post(
        f"{API}/conversations/{cid}/messages",
        headers=alice["headers"],
        json={"body": "Safe check-in message"},
    )
    assert m1.status_code == 201
    mid = m1.json()["id"]

    convs = await client.get(f"{API}/conversations", headers=bob["headers"])
    assert convs.status_code == 200 and any(c["id"] == cid for c in convs.json())
    msgs = await client.get(f"{API}/conversations/{cid}/messages", headers=bob["headers"])
    assert msgs.status_code == 200 and any(m["id"] == mid for m in msgs.json())

    d_msg = await client.delete(f"{API}/conversations/{cid}/messages/{mid}", headers=alice["headers"])
    assert d_msg.status_code == 204
    checks += 3

    # Block closes conversation and prevents messaging; unblock allows fresh conversation request
    assert (await client.post(f"{API}/users/{alice['public_profile_id']}/block", headers=bob["headers"])).status_code == 204
    assert (
        await client.post(f"{API}/conversations/{cid}/messages", headers=alice["headers"], json={"body": "Blocked"})
    ).status_code == 403
    assert (await client.delete(f"{API}/users/{alice['public_profile_id']}/block", headers=bob["headers"])).status_code == 204
    assert (
        await client.post(f"{API}/conversations/{cid}/messages", headers=alice["headers"], json={"body": "Old blocked thread"})
    ).status_code == 403
    re_req = await client.post(
        f"{API}/conversations",
        headers=alice["headers"],
        json={"target_profile_id": bob["public_profile_id"]},
    )
    assert re_req.status_code == 201
    new_cid = re_req.json()["id"]
    assert (await client.post(f"{API}/conversations/{new_cid}/accept", headers=bob["headers"])).status_code == 200
    assert (
        await client.post(f"{API}/conversations/{new_cid}/messages", headers=alice["headers"], json={"body": "Fresh thread after unblock"})
    ).status_code == 201
    checks += 2

    return checks, "FR-062 pro DM gate, peer accept/decline, encrypted messaging, delete & block/unblock OK"


# ---------------------------------------------------------------------------
# Feature 12: Digital Incident Diary (F-18, FR-180..184)
# ---------------------------------------------------------------------------
async def test_f18_incident_diary(
    client: httpx.AsyncClient, ctx: dict[str, Any]
) -> tuple[int, str]:
    runner: E2ERunner = ctx["runner"]
    adm_hdrs = ctx["admin"]["headers"]
    checks = 0

    owner = await runner.register_user(client, phone=runner.next_phone(), handle=runner.next_handle("diary"))
    o_hdrs = owner["headers"]

    c = await client.post(
        f"{API}/diary/entries",
        headers=o_hdrs,
        json={
            "title": "Incident log 1",
            "narrative": "Took my phone and threatened me.",
            "location_text": "Bole, Addis Ababa",
            "tags": ["coercion"],
        },
    )
    assert c.status_code == 201
    eid = c.json()["id"]
    sha1 = c.json()["content_sha256"]
    assert len((await client.get(f"{API}/diary/entries", headers=o_hdrs)).json()) == 1

    # FR-182: Admin cannot read another user's private diary entry
    assert (await client.get(f"{API}/diary/entries/{eid}", headers=adm_hdrs)).status_code == 404
    checks += 2

    # Edit updates integrity digest
    ed = await client.patch(
        f"{API}/diary/entries/{eid}",
        headers=o_hdrs,
        json={"narrative": "Took my phone, keys, and threatened me."},
    )
    assert ed.status_code == 200 and ed.json()["content_sha256"] != sha1

    # Audio gated by incident_diary_audio consent
    assert (
        await client.post(
            f"{API}/diary/entries/{eid}/audio",
            headers=o_hdrs,
            files={"file": ("voice.ogg", b"OggS-E2E-DIARY-CLIP", "audio/ogg")},
        )
    ).status_code == 403
    await client.post(
        f"{API}/consents",
        headers=o_hdrs,
        json={"purpose": "incident_diary_audio", "policy_version": "2026-11-v1"},
    )
    up = await client.post(
        f"{API}/diary/entries/{eid}/audio",
        headers=o_hdrs,
        files={"file": ("voice.ogg", b"OggS-E2E-DIARY-CLIP", "audio/ogg")},
    )
    assert up.status_code == 200 and up.json()["has_audio"] is True
    dl = await client.get(f"{API}/diary/entries/{eid}/audio", headers=o_hdrs)
    assert dl.status_code == 200 and dl.content == b"OggS-E2E-DIARY-CLIP"
    checks += 3

    # Export includes FR-184 disclaimer & edit history; delete removes entry
    exp = await client.get(f"{API}/diary/export", headers=o_hdrs)
    assert exp.status_code == 200 and "not represent or guarantee" in exp.json()["disclaimer"]
    assert len(exp.json()["entries"][0]["edit_history"]) == 2
    assert (await client.delete(f"{API}/diary/entries/{eid}", headers=o_hdrs)).status_code == 204
    assert (await client.get(f"{API}/diary/entries/{eid}", headers=o_hdrs)).status_code == 404
    checks += 2

    return checks, "Encrypted diary CRUD, admin isolation, audio consent/roundtrip, export disclaimer & delete OK"


# ---------------------------------------------------------------------------
# Feature 13: Trusted Contacts (F-20, FR-200..203)
# ---------------------------------------------------------------------------
async def test_f20_trusted_contacts(
    client: httpx.AsyncClient, ctx: dict[str, Any]
) -> tuple[int, str]:
    runner: E2ERunner = ctx["runner"]
    checks = 0

    owner = await runner.register_user(client, phone=runner.next_phone(), handle=runner.next_handle("tc_own"))
    friend = await runner.register_user(client, phone=runner.next_phone(), handle=runner.next_handle("tc_fr"))

    assert (
        await client.post(
            f"{API}/trusted-contacts",
            headers=owner["headers"],
            json={"display_name": "Sis", "contact_channel": "sms", "phone": "0911778800"},
        )
    ).status_code == 403
    await client.post(
        f"{API}/consents",
        headers=owner["headers"],
        json={"purpose": "trusted_contact_sharing", "policy_version": "2026-11-v1"},
    )
    checks += 1

    # SMS contact with simulated confirmation code
    sms = await client.post(
        f"{API}/trusted-contacts",
        headers=owner["headers"],
        json={"display_name": "Sister", "contact_channel": "sms", "phone": "0911778800"},
    )
    assert sms.status_code == 201 and sms.json()["simulated_confirmation_code"]
    code = sms.json()["simulated_confirmation_code"]
    assert (
        await client.post(
            f"{API}/trusted-contacts/{sms.json()['id']}/confirm",
            headers=owner["headers"],
            json={"confirmation_code": "000000"},
        )
    ).status_code == 400
    ok_sms = await client.post(
        f"{API}/trusted-contacts/{sms.json()['id']}/confirm",
        headers=owner["headers"],
        json={"confirmation_code": code},
    )
    assert ok_sms.status_code == 200 and ok_sms.json()["status"] == "confirmed"
    checks += 2

    # In-app contact confirmed by friend + list + revoke
    in_app = await client.post(
        f"{API}/trusted-contacts",
        headers=owner["headers"],
        json={
            "display_name": "Trusted Peer",
            "contact_channel": "in_app",
            "target_profile_id": friend["public_profile_id"],
        },
    )
    assert in_app.status_code == 201
    ia_id = in_app.json()["id"]
    assert (await client.post(f"{API}/trusted-contacts/{ia_id}/confirm", headers=owner["headers"])).status_code == 403
    assert (await client.post(f"{API}/trusted-contacts/{ia_id}/confirm", headers=friend["headers"])).json()["status"] == "confirmed"
    assert len((await client.get(f"{API}/trusted-contacts", headers=owner["headers"])).json()) == 2
    rev = await client.post(f"{API}/trusted-contacts/{sms.json()['id']}/revoke", headers=owner["headers"])
    assert rev.status_code == 200 and rev.json()["status"] == "revoked"
    checks += 2

    return checks, "Consent gate, SMS code confirm, in-app peer confirm, list & revoke OK"


# ---------------------------------------------------------------------------
# Feature 14: Institutional Dashboard & Private Reviews (F-22, F-24)
# ---------------------------------------------------------------------------
async def test_f22_f24_institutions_and_private_reviews(
    client: httpx.AsyncClient, ctx: dict[str, Any]
) -> tuple[int, str]:
    runner: E2ERunner = ctx["runner"]
    org_id = ctx["e2e_org_id"]
    org_owner = ctx["e2e_org_owner"]
    adm_hdrs = ctx["admin"]["headers"]
    checks = 0

    outsider = await runner.register_user(client, phone=runner.next_phone(), handle=runner.next_handle("outsider"))

    # 1. Institution membership & isolation (FR-221)
    my_orgs = await client.get(f"{API}/institution/me", headers=org_owner["headers"])
    assert my_orgs.status_code == 200 and any(o["organization_id"] == org_id for o in my_orgs.json())
    assert (await client.get(f"{API}/institution/{org_id}/requests", headers=outsider["headers"])).status_code == 403
    assert (await client.get(f"{API}/institution/{org_id}/reviews", headers=outsider["headers"])).status_code == 403
    checks += 2

    # 2. Private anonymous review + escalation -> non-public -> org response -> admin escalation queue
    rev = await client.post(
        f"{API}/directory/organizations/{org_id}/reviews",
        headers=outsider["headers"],
        json={
            "service_quality_score": 4,
            "accessibility_score": 2,
            "missing_services": ["sign_language_interpreter"],
            "accessibility_issues": ["no_ramp"],
            "comment": "Kind staff, missing wheelchair ramp.",
            "escalate_to_admin": True,
        },
    )
    assert rev.status_code == 201 and "never published publicly" in rev.json()["privacy_warning"]
    rev_id = rev.json()["id"]

    pub_org = (await client.get(f"{API}/directory/organizations/{org_id}")).json()
    assert "reviews" not in pub_org

    org_revs = await client.get(f"{API}/institution/{org_id}/reviews", headers=org_owner["headers"])
    assert org_revs.status_code == 200 and any(r["id"] == rev_id for r in org_revs.json())
    assert all("user_id" not in r for r in org_revs.json())

    reply = await client.post(
        f"{API}/institution/{org_id}/reviews/{rev_id}/respond",
        headers=org_owner["headers"],
        json={"institution_response": "Thank you; ramp installation scheduled."},
    )
    assert reply.status_code == 200 and reply.json()["institution_response"]

    esc = await client.get(f"{API}/admin/reviews/escalated", headers=adm_hdrs)
    assert esc.status_code == 200 and any(r["id"] == rev_id for r in esc.json())
    checks += 4

    return checks, "Org dashboard isolation, private non-public review, org reply & admin escalation OK"


# ---------------------------------------------------------------------------
# Feature 15: Group Video Sessions (F-13, FR-130..133)
# ---------------------------------------------------------------------------
async def test_f13_group_sessions(
    client: httpx.AsyncClient, ctx: dict[str, Any]
) -> tuple[int, str]:
    runner: E2ERunner = ctx["runner"]
    pro_hdrs = ctx["verified_pro"]["headers"]
    checks = 0

    member = await runner.register_user(client, phone=runner.next_phone(), handle=runner.next_handle("sessmem"))
    assert (
        await client.post(
            f"{API}/sessions",
            headers=member["headers"],
            json={
                "title_i18n": {"en": "Unauthorized"},
                "scheduled_at": (datetime.now(UTC) + timedelta(days=1)).isoformat(),
                "meeting_url": "https://meet.google.com/aaa-bbbb-ccc",
            },
        )
    ).status_code == 403

    created = await client.post(
        f"{API}/sessions",
        headers=pro_hdrs,
        json={
            "title_i18n": {"en": f"E2E Healing Circle {runner.tag}"},
            "scheduled_at": (datetime.now(UTC) + timedelta(days=2)).isoformat(),
            "meeting_url": "https://meet.google.com/xyz-uvwx-rst",
            "eligibility_policy": "open_registered",
        },
    )
    assert created.status_code == 201
    sid = created.json()["id"]
    checks += 2

    # Listing & non-registered detail omit meeting_url (FR-132)
    lst = (await client.get(f"{API}/sessions")).json()
    assert all("meeting_url" not in s for s in lst)
    before = (await client.get(f"{API}/sessions/{sid}", headers=member["headers"])).json()
    assert before["meeting_url"] is None

    # Register -> meeting_url revealed; host removes participant -> hidden again
    assert (await client.post(f"{API}/sessions/{sid}/register", headers=member["headers"])).status_code == 200
    after = (await client.get(f"{API}/sessions/{sid}", headers=member["headers"])).json()
    assert after["meeting_url"] == "https://meet.google.com/xyz-uvwx-rst"

    rm = await client.post(
        f"{API}/sessions/{sid}/participants/{member['public_profile_id']}/manage",
        headers=pro_hdrs,
        json={"action": "remove"},
    )
    assert rm.status_code == 200
    after_rm = (await client.get(f"{API}/sessions/{sid}", headers=member["headers"])).json()
    assert after_rm["meeting_url"] is None
    checks += 3

    return checks, "Pro host scheduling, invitee-only Meet URL gating, register & host removal OK"


# ---------------------------------------------------------------------------
# Feature 16: Policymaker Anonymous Aggregate Analytics (F-14, FR-140..144)
# ---------------------------------------------------------------------------
async def test_f14_policymaker_analytics(
    client: httpx.AsyncClient, ctx: dict[str, Any]
) -> tuple[int, str]:
    runner: E2ERunner = ctx["runner"]
    pol_hdrs = ctx["policymaker"]["headers"]
    org_id = ctx["e2e_org_id"]
    checks = 0

    reg = await runner.register_user(client, phone=runner.next_phone(), handle=runner.next_handle("no_pol"))
    assert (await client.get(f"{API}/analytics/summary", headers=reg["headers"])).status_code == 403
    checks += 1

    tag_k = f"e2e_legal_{runner.tag}"
    tag_sup = f"e2e_rare_{runner.tag}"
    for i in range(5):
        missing = [tag_k, tag_sup] if i < 2 else [tag_k]
        r = await client.post(
            f"{API}/directory/organizations/{org_id}/reviews",
            headers=reg["headers"],
            json={"service_quality_score": 4, "accessibility_score": 4, "missing_services": missing},
        )
        assert r.status_code == 201

    stats = await client.get(f"{API}/analytics/summary", headers=pol_hdrs)
    assert stats.status_code == 200
    data = stats.json()
    assert data["suppression_threshold"] == 5
    by_lbl = {b["label"]: b for b in data["reported_missing_services"]}
    assert by_lbl[tag_k] == {"label": tag_k, "count": 5, "suppressed": False}
    assert by_lbl[tag_sup] == {"label": tag_sup, "count": None, "suppressed": True}
    checks += 2

    return checks, "Policymaker RBAC & k-anonymity (k>=5) suppression verified"


# ---------------------------------------------------------------------------
# Feature 17: Live Location Sharing (F-12, FR-120..125)
# ---------------------------------------------------------------------------
async def test_f12_live_location_sharing(
    client: httpx.AsyncClient, ctx: dict[str, Any]
) -> tuple[int, str]:
    runner: E2ERunner = ctx["runner"]
    checks = 0

    owner = await runner.register_user(client, phone=runner.next_phone(), handle=runner.next_handle("loc_own"))
    friend = await runner.register_user(client, phone=runner.next_phone(), handle=runner.next_handle("loc_fr"))
    stranger = await runner.register_user(client, phone=runner.next_phone(), handle=runner.next_handle("loc_str"))

    assert (
        await client.post(
            f"{API}/location-shares",
            headers=owner["headers"],
            json={"purpose": "trusted_contact", "duration_minutes": 30, "recipient_profile_ids": [friend["public_profile_id"]]},
        )
    ).status_code == 403

    await client.post(
        f"{API}/consents",
        headers=owner["headers"],
        json={"purpose": "live_location_sharing", "policy_version": "2026-11-v1"},
    )
    share = await client.post(
        f"{API}/location-shares",
        headers=owner["headers"],
        json={"purpose": "trusted_contact", "duration_minutes": 30, "recipient_profile_ids": [friend["public_profile_id"]]},
    )
    assert share.status_code == 201
    sid = share.json()["id"]
    checks += 2

    ping = await client.post(f"{API}/location-shares/{sid}/ping", headers=owner["headers"], json={"lat": 9.01, "lng": 38.75})
    assert ping.status_code == 200 and ping.json()["is_stale"] is False
    assert len((await client.get(f"{API}/location-shares/active", headers=owner["headers"])).json()) >= 1
    assert (await client.get(f"{API}/location-shares/{sid}", headers=friend["headers"])).json()["last_lat"] == 9.01
    assert (await client.get(f"{API}/location-shares/{sid}", headers=stranger["headers"])).status_code == 403
    checks += 2

    stopped = await client.post(f"{API}/location-shares/{sid}/stop", headers=owner["headers"])
    assert stopped.status_code == 200 and stopped.json()["status"] == "stopped"
    assert (await client.get(f"{API}/location-shares/{sid}", headers=friend["headers"])).status_code == 403
    checks += 1

    return checks, "Location consent gate, active list, ping, recipient scoping & immediate stop OK"


# ---------------------------------------------------------------------------
# Feature 18: SOS, Duress Signal & FR-104 Nearby-User SOS (F-08, F-09, FR-104)
# ---------------------------------------------------------------------------
async def test_f08_f09_fr104_safety_sos_duress_nearby(
    client: httpx.AsyncClient, ctx: dict[str, Any]
) -> tuple[int, str]:
    runner: E2ERunner = ctx["runner"]
    checks = 0

    # Login seeded Fayda-verified users for FR-104 nearby responder + sender
    u_sender = await runner.login_user(client, identifier="+251911000101", password="BuddyDemo!2026")
    u_resp = await runner.login_user(client, identifier="+251911000102", password="BuddyDemo!2026")
    ctx["fayda_1"] = u_sender
    ctx["fayda_2"] = u_resp

    # Setup pledges + confirmed trusted contacts on both
    for usr, sms_num in ((u_sender, "0911110001"), (u_resp, "0911110002")):
        await client.post(f"{API}/auth/safety-pledge", headers=usr["headers"])
        await client.post(
            f"{API}/consents",
            headers=usr["headers"],
            json={"purpose": "trusted_contact_sharing", "policy_version": "2026-11-v1"},
        )
        tc = (
            await client.post(
                f"{API}/trusted-contacts",
                headers=usr["headers"],
                json={"display_name": "E2E Contact", "contact_channel": "sms", "phone": sms_num},
            )
        ).json()
        await client.post(
            f"{API}/trusted-contacts/{tc['id']}/confirm",
            headers=usr["headers"],
            json={"confirmation_code": tc["simulated_confirmation_code"]},
        )

    # Also add u_resp as in-app trusted contact of u_sender for acknowledgement test
    ia_tc = (
        await client.post(
            f"{API}/trusted-contacts",
            headers=u_sender["headers"],
            json={"display_name": "InApp Ally", "contact_channel": "in_app", "target_profile_id": u_resp["public_profile_id"]},
        )
    ).json()
    await client.post(f"{API}/trusted-contacts/{ia_tc['id']}/confirm", headers=u_resp["headers"])
    checks += 1

    # 1. Duress PIN + Duress event + FR-104 forbids nearby broadcast on duress
    assert (await client.put(f"{API}/safety/duress-pin", headers=u_sender["headers"], json={"duress_pin": "4321"})).status_code == 204
    assert (
        await client.post(
            f"{API}/safety/duress",
            headers=u_sender["headers"],
            json={"trigger_method": "button", "notify_nearby_users": True, "lat": 8.9806, "lng": 38.7578},
        )
    ).status_code == 400
    dur = await client.post(f"{API}/safety/duress", headers=u_sender["headers"], json={"trigger_method": "shake"})
    assert dur.status_code == 201
    dur_id = dur.json()["id"]
    assert (await client.post(f"{API}/safety/events/{dur_id}/cancel", headers=u_sender["headers"], json={"duress_pin": "9999"})).status_code == 403
    assert (await client.post(f"{API}/safety/events/{dur_id}/cancel", headers=u_sender["headers"], json={"duress_pin": "4321"})).json()["status"] == "cancelled"
    checks += 2

    # 2. FR-104 Nearby Responder presence + SOS broadcast + acknowledgement + live distance + audio + repeat-ping + false-alarm
    await client.post(
        f"{API}/consents",
        headers=u_resp["headers"],
        json={"purpose": "nearby_sos_responder", "policy_version": "2026-12-v1"},
    )
    pres = await client.put(
        f"{API}/safety/nearby/presence",
        headers=u_resp["headers"],
        json={"is_available": True, "lat": 8.9850, "lng": 38.7578, "radius_meters": 1500},
    )
    assert pres.status_code == 200 and pres.json()["is_available"] is True
    assert (await client.get(f"{API}/safety/nearby/presence", headers=u_resp["headers"])).status_code == 200

    await client.post(
        f"{API}/consents",
        headers=u_sender["headers"],
        json={"purpose": "nearby_sos_broadcast", "policy_version": "2026-12-v1"},
    )
    sos = await client.post(
        f"{API}/safety/sos",
        headers=u_sender["headers"],
        json={"trigger_method": "button", "note": "E2E urgent SOS", "lat": 8.9806, "lng": 38.7578},
    )
    assert sos.status_code == 201
    sos_id = sos.json()["id"]
    assert "No live police" in sos.json()["honest_status_notice"]
    assert any(d["is_simulated"] for d in sos.json()["deliveries"])

    # Events list, detail, repeat-ping, and trusted-contact ack
    assert any(e["id"] == sos_id for e in (await client.get(f"{API}/safety/events", headers=u_sender["headers"])).json())
    assert (await client.get(f"{API}/safety/events/{sos_id}", headers=u_sender["headers"])).status_code == 200
    assert (await client.post(f"{API}/safety/events/{sos_id}/repeat-ping", headers=u_sender["headers"])).status_code == 200
    assert (await client.post(f"{API}/safety/events/{sos_id}/acknowledge", headers=u_resp["headers"])).json()["status"] == "acknowledged"
    checks += 3

    # Audio consent + upload + delete
    assert (
        await client.post(
            f"{API}/safety/events/{sos_id}/audio",
            headers=u_sender["headers"],
            files={"file": ("sos.ogg", b"OggS-E2E-SOS", "audio/ogg")},
        )
    ).status_code == 403
    await client.post(
        f"{API}/consents",
        headers=u_sender["headers"],
        json={"purpose": "sos_audio_recording", "policy_version": "2026-11-v1"},
    )
    assert (
        await client.post(
            f"{API}/safety/events/{sos_id}/audio",
            headers=u_sender["headers"],
            files={"file": ("sos.ogg", b"OggS-E2E-SOS", "audio/ogg")},
        )
    ).json()["has_audio"] is True
    assert (await client.delete(f"{API}/safety/events/{sos_id}/audio", headers=u_sender["headers"])).status_code == 204
    checks += 2

    # Nearby alert list, respond, distance update & false-alarm on fresh SOS
    alerts = (await client.get(f"{API}/safety/nearby/alerts", headers=u_resp["headers"])).json()
    my_alert = next(a for a in alerts if a["safety_event_id"] == sos_id)
    did = my_alert["delivery_id"]
    resp_ack = await client.post(
        f"{API}/safety/nearby/alerts/{did}/respond",
        headers=u_resp["headers"],
        json={"action": "checking_safely", "agree_live_distance": True},
    )
    assert resp_ack.status_code == 200 and resp_ack.json()["sender_handle"]
    dist = await client.post(
        f"{API}/safety/nearby/alerts/{did}/distance-update",
        headers=u_resp["headers"],
        json={"lat": 8.9815, "lng": 38.7578},
    )
    assert dist.status_code == 200 and dist.json()["current_distance_meters"] < 500
    fa = await client.post(f"{API}/safety/events/{sos_id}/false-alarm", headers=u_sender["headers"])
    assert fa.status_code == 200 and fa.json()["status"] == "false_alarm"

    # Abuse report on nearby alert
    rep = await client.post(
        f"{API}/safety/nearby/alerts/{did}/report",
        headers=u_resp["headers"],
        json={"reason": "harassment", "block_sender": False},
    )
    assert rep.status_code == 204
    checks += 3

    return checks, "Duress PIN, SOS delivery, repeat-ping, audio consent/delete, false-alarm & FR-104 nearby alerts OK"


# ---------------------------------------------------------------------------
# Feature 19: Walking Buddy (F-01, FR-070..073)
# ---------------------------------------------------------------------------
async def test_f01_walking_buddy(
    client: httpx.AsyncClient, ctx: dict[str, Any]
) -> tuple[int, str]:
    runner: E2ERunner = ctx["runner"]
    b1 = ctx["fayda_1"]
    b2 = ctx["fayda_2"]
    checks = 0

    non_fayda = await runner.register_user(client, phone=runner.next_phone(), handle=runner.next_handle("nofayda"))
    win_start = (datetime.now(UTC) + timedelta(minutes=10)).isoformat()
    win_end = (datetime.now(UTC) + timedelta(minutes=50)).isoformat()
    req_body = {
        "origin_area": "Bole Medhanialem",
        "destination_area": "Megenagna",
        "departure_window_start": win_start,
        "departure_window_end": win_end,
    }
    assert (await client.post(f"{API}/walking-buddy/requests", headers=non_fayda["headers"], json=req_body)).status_code == 403
    checks += 1

    r1 = await client.post(f"{API}/walking-buddy/requests", headers=b1["headers"], json=req_body)
    assert r1.status_code == 201 and "never proves" in r1.json()["safety_disclaimer"]
    r2 = await client.post(f"{API}/walking-buddy/requests", headers=b2["headers"], json=req_body)
    assert r2.status_code == 201

    cands = (await client.get(f"{API}/walking-buddy/requests/{r1.json()['id']}/candidates", headers=b1["headers"])).json()
    assert any(c["id"] == r2.json()["id"] for c in cands)

    m = (
        await client.post(
            f"{API}/walking-buddy/matches",
            headers=b1["headers"],
            json={"my_request_id": r1.json()["id"], "candidate_request_id": r2.json()["id"]},
        )
    ).json()
    assert m["status"] == "proposed"
    mid = m["id"]

    active = (await client.post(f"{API}/walking-buddy/matches/{mid}/consent", headers=b2["headers"])).json()
    assert active["status"] == "active"
    checks += 2

    # Attach live location, check-in, escalate to SOS
    await client.post(
        f"{API}/consents",
        headers=b1["headers"],
        json={"purpose": "live_location_sharing", "policy_version": "2026-11-v1"},
    )
    loc = (
        await client.post(
            f"{API}/location-shares",
            headers=b1["headers"],
            json={"purpose": "walking_buddy", "duration_minutes": 45, "recipient_profile_ids": [b2["public_profile_id"]]},
        )
    ).json()
    assert (
        await client.post(
            f"{API}/walking-buddy/matches/{mid}/attach-location",
            headers=b1["headers"],
            json={"location_session_id": loc["id"]},
        )
    ).json()["my_location_session_id"] == loc["id"]
    assert (await client.post(f"{API}/walking-buddy/matches/{mid}/check-in", headers=b1["headers"])).status_code == 200
    esc = await client.post(f"{API}/walking-buddy/matches/{mid}/escalate", headers=b1["headers"])
    assert esc.status_code == 200 and esc.json()["event_type"] == "sos"

    # Second match -> cancel flow
    r3 = (await client.post(f"{API}/walking-buddy/requests", headers=b1["headers"], json=req_body)).json()
    r4 = (await client.post(f"{API}/walking-buddy/requests", headers=b2["headers"], json=req_body)).json()
    m2 = (
        await client.post(
            f"{API}/walking-buddy/matches",
            headers=b1["headers"],
            json={"my_request_id": r3["id"], "candidate_request_id": r4["id"]},
        )
    ).json()
    canc = await client.post(f"{API}/walking-buddy/matches/{m2['id']}/cancel", headers=b1["headers"])
    assert canc.status_code == 200 and canc.json()["status"] == "cancelled"
    checks += 3

    return checks, "Fayda/pledge/contact gates, candidates, mutual consent, location attach, check-in, escalate & cancel OK"


# ---------------------------------------------------------------------------
# Feature 20: Voice-Based Interaction (F-21, FR-210..213)
# ---------------------------------------------------------------------------
async def test_f21_voice_interaction(
    client: httpx.AsyncClient, ctx: dict[str, Any]
) -> tuple[int, str]:
    checks = 0
    assert (
        await client.post(
            f"{API}/voice/interpret",
            json={"transcript": "help me sos", "language": "en", "mic_permission_confirmed": False},
        )
    ).status_code == 403

    cases = [
        ("እርዳታ አደጋ", "am", "trigger_sos"),
        ("hide camouflage", "en", "quick_exit"),
        ("buufata clinic", "om", "open_directory"),
        ("legal rights", "en", "open_resources"),
        ("boqonnaa breathe", "om", "open_self_care"),
        ("ማስታወሻ", "am", "open_diary"),
        ("random phrase", "ti", "unknown"),
    ]
    for transcript, lang, expected in cases:
        r = await client.post(
            f"{API}/voice/interpret",
            json={"transcript": transcript, "language": lang, "mic_permission_confirmed": True},
        )
        assert r.status_code == 200
        d = r.json()
        assert d["intent"] == expected and d["audio_retained"] is False and d["non_voice_fallback"]
    checks += 2

    return checks, "Mic permission gate, 7 multilingual voice intents (en/am/om/ti), audio_retained=False OK"


# ---------------------------------------------------------------------------
# Feature 21: Data Retention & Hard-Deletion Sweep (NFR-014)
# ---------------------------------------------------------------------------
async def test_nfr014_retention_sweep(
    client: httpx.AsyncClient, ctx: dict[str, Any]
) -> tuple[int, str]:
    runner: E2ERunner = ctx["runner"]
    adm_hdrs = ctx["admin"]["headers"]
    checks = 0

    non_adm = await runner.register_user(client, phone=runner.next_phone(), handle=runner.next_handle("noadm"))
    assert (await client.post(f"{API}/admin/retention/sweep", headers=non_adm["headers"])).status_code == 403
    checks += 1

    sweep = await client.post(f"{API}/admin/retention/sweep", headers=adm_hdrs)
    assert sweep.status_code == 200, f"retention sweep failed: {sweep.status_code} {sweep.text}"
    body = sweep.json()
    assert "purged_refresh_tokens" in body and "purged_location_sessions" in body
    checks += 1

    return checks, f"Admin RBAC & retention sweep endpoint OK ({body})"


async def wait_for_server(client: httpx.AsyncClient, timeout_s: float = 20.0) -> None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        try:
            r = await client.get(f"{BASE_URL}/health", timeout=2.0)
            if r.status_code == 200:
                return
        except httpx.HTTPError:
            pass
        await asyncio.sleep(0.5)
    raise RuntimeError(f"Server at {BASE_URL} did not become healthy within {timeout_s}s")


async def main() -> int:
    skip_rag = "--skip-rag" in sys.argv
    runner = E2ERunner()
    ctx: dict[str, Any] = {"runner": runner}
    async with httpx.AsyncClient(timeout=60.0) as client:
        await wait_for_server(client)
        await runner.run_feature("01. Foundation, WAF, Headers & Rate Limiting", test_f00_foundation_waf_ratelimit, client, ctx)
        await runner.run_feature("02. Auth, Guest, Profiles, Rotation & Quick-Lock", test_f01_auth_guest_profile_quicklock, client, ctx)
        await runner.run_feature("03. Consent Management (F-15)", test_f15_consent_management, client, ctx)
        await runner.run_feature("04. Human Verification (Pro & Org)", test_f00_human_verification, client, ctx)
        await runner.run_feature("05. Support Directory & Map (F-03)", test_f03_directory_and_map, client, ctx)
        await runner.run_feature("06. Resource Library & i18n Gate (F-06, F-25)", test_f06_resource_library, client, ctx)
        await runner.run_feature("07. Self-Care Feed & Self-Assessment (F-16, F-19)", test_f16_f19_self_care_and_assessment, client, ctx)
        if not skip_rag:
            await runner.run_feature("08. RAG Support Assistant (F-02)", test_f02_rag_support_assistant, client, ctx)
        await runner.run_feature("09. Circles, Community & Moderation (F-04, F-26)", test_f04_f26_community_circles_moderation, client, ctx)
        await runner.run_feature("10. Professional Educational Content (F-17)", test_f17_educational_content, client, ctx)
        await runner.run_feature("11. Private Messaging & Blocking (F-10)", test_f10_private_messaging_and_blocking, client, ctx)
        await runner.run_feature("12. Digital Incident Diary (F-18)", test_f18_incident_diary, client, ctx)
        await runner.run_feature("13. Trusted Contacts (F-20)", test_f20_trusted_contacts, client, ctx)
        await runner.run_feature("14. Institutional Dashboard & Private Reviews (F-22, F-24)", test_f22_f24_institutions_and_private_reviews, client, ctx)
        await runner.run_feature("15. Group Video Sessions (F-13)", test_f13_group_sessions, client, ctx)
        await runner.run_feature("16. Policymaker Aggregate Analytics (F-14)", test_f14_policymaker_analytics, client, ctx)
        await runner.run_feature("17. Live Location Sharing (F-12)", test_f12_live_location_sharing, client, ctx)
        await runner.run_feature("18. SOS, Duress & FR-104 Nearby Alerts (F-08, F-09)", test_f08_f09_fr104_safety_sos_duress_nearby, client, ctx)
        await runner.run_feature("19. Walking Buddy (F-01)", test_f01_walking_buddy, client, ctx)
        await runner.run_feature("20. Voice-Based Interaction (F-21)", test_f21_voice_interaction, client, ctx)
        await runner.run_feature("21. Data Retention & Hard-Deletion Sweep (NFR-014)", test_nfr014_retention_sweep, client, ctx)

    failed = [r for r in runner.results if not r.passed]
    print(f"\nSummary: {len(runner.results) - len(failed)}/{len(runner.results)} features passed.")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
