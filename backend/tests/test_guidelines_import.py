"""PostgreSQL integration tests for curated 5-language playbooks & guidelines import."""

from pathlib import Path

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.resources.guidelines_importer import import_curated_guidelines_and_playbooks


async def test_curated_guidelines_and_playbooks_import_multilingual_and_filtering(
    pg_client: AsyncClient,
    pg_db_session: tuple[AsyncSession, Path],
) -> None:
    db, _ = pg_db_session

    first_count = await import_curated_guidelines_and_playbooks(db)
    await db.commit()
    # 12 Playbooks + 4 Tier (i) + 21 Batch 1 + 16 Batch 2 = 53 entries (R13 & R28 pending_review)
    assert first_count == 53

    # Idempotent re-run
    assert await import_curated_guidelines_and_playbooks(db) == 0

    # Browse playbooks in Afaan Oromoo -> returns all 12 translated with unreviewed warning
    om_playbooks = await pg_client.get(
        "/api/v1/resources",
        params={"lang": "om", "tag": "playbook", "limit": 50},
    )
    assert om_playbooks.status_code == 200
    items = om_playbooks.json()
    assert len(items) == 12
    for item in items:
        assert item["title"]["resolved_lang"] == "om"
        assert item["body"]["resolved_lang"] == "om"

    # Medical playbook exposes 72h PEP & 120h EC and flags unreviewed Amharic safety translation
    am_health = await pg_client.get(
        "/api/v1/resources",
        params={"lang": "am", "tag": "C9", "limit": 50},
    )
    assert am_health.status_code == 200
    health_items = am_health.json()
    assert any(h["external_ref"] == "GUIDE-C9-POST-RAPE" for h in health_items)
    c9_guide = next(h for h in health_items if h["external_ref"] == "GUIDE-C9-POST-RAPE")
    assert c9_guide["title"]["review_warning"] is not None
    assert "72" in c9_guide["summary"]["text"]

    # Pending items (R13, R28) & excluded items (R29, R35, R46) never appear in public endpoint
    all_pub = await pg_client.get("/api/v1/resources", params={"limit": 100})
    assert all_pub.status_code == 200
    pub_refs = {item["external_ref"] for item in all_pub.json() if item["external_ref"]}
    assert len(pub_refs) == 51
    assert "R13" not in pub_refs
    assert "R28" not in pub_refs
    assert "R29" not in pub_refs
    assert "R35" not in pub_refs
    assert "R46" not in pub_refs
