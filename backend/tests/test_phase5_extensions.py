"""Integration tests for Phase 5 backend governance, verification, and directory extensions."""

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_phase5_fayda_demo_export_and_self_delete(pg_client: AsyncClient) -> None:
    reg = await pg_client.post(
        "/api/v1/auth/register",
        json={
            "email": "phase5gov@example.com",
            "password": "StrongPassword!2026",
            "pseudonym_handle": "phase5_gov_user",
            "preferred_lang": "en",
        },
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Grant consent + record a mood check-in + diary entry before exporting
    c_res = await pg_client.post(
        "/api/v1/consents",
        headers=headers,
        json={"purpose": "location_discovery", "policy_version": "2026-11-v1"},
    )
    assert c_res.status_code == 200
    m_res = await pg_client.post(
        "/api/v1/self-care/mood",
        headers=headers,
        json={"mood": "good"},
    )
    assert m_res.status_code == 201
    d_res = await pg_client.post(
        "/api/v1/diary/entries",
        headers=headers,
        json={"title": "Phase 5 note", "narrative": "Verifying export and deletion."},
    )
    assert d_res.status_code == 201

    # Toggle prototype Fayda verification in test/dev mode
    fayda = await pg_client.post(
        "/api/v1/verification/fayda-demo",
        headers=headers,
        json={"verified": True},
    )
    assert fayda.status_code == 200
    assert fayda.json()["is_fayda_verified_dummy"] is True
    assert "restricted_user" in fayda.json()["roles"]

    # Track empty assistance requests list
    my_reqs = await pg_client.get("/api/v1/directory/assistance-requests/me", headers=headers)
    assert my_reqs.status_code == 200
    assert my_reqs.json() == []

    # Export user data requires step-up / password re-authentication
    denied_export = await pg_client.get("/api/v1/me/export", headers=headers)
    assert denied_export.status_code == 401

    step_up = await pg_client.post(
        "/api/v1/auth/step-up",
        headers=headers,
        json={"current_password": "StrongPassword!2026"},
    )
    assert step_up.status_code == 200
    export_res = await pg_client.get(
        "/api/v1/me/export",
        headers={**headers, "X-Step-Up-Token": step_up.json()["step_up_token"]},
    )
    assert export_res.status_code == 200
    export_json = export_res.json()
    assert export_json["account"]["email"] == "phase5gov@example.com"
    assert export_json["public_profile"]["pseudonym_handle"] == "phase5_gov_user"
    assert export_json["mood_checkins_count"] == 1
    assert len(export_json["diary_entries"]) == 1

    # Self-delete account rejects missing or wrong password, then succeeds with current_password
    assert (await pg_client.delete("/api/v1/me/account", headers=headers)).status_code == 401
    assert (
        await pg_client.request(
            "DELETE",
            "/api/v1/me/account",
            headers=headers,
            json={"current_password": "WrongPassword!999"},
        )
    ).status_code == 401
    del_res = await pg_client.request(
        "DELETE",
        "/api/v1/me/account",
        headers=headers,
        json={"current_password": "StrongPassword!2026"},
    )
    assert del_res.status_code == 200
    assert del_res.json()["deleted"] is True

    me_after = await pg_client.get("/api/v1/me/account", headers=headers)
    assert me_after.status_code in (401, 403, 404)
