"""Tests for deduplicated researched CSV directory, geocoding precision, and hotline import."""

from pathlib import Path

from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.directory.importer import import_researched_directory
from app.modules.directory.models import ServiceListing
from app.modules.resources.models import Resource
from app.seed import seed_demo_data


async def test_researched_directory_import_deduplication_and_precision(
    pg_client: AsyncClient,
    pg_db_session: tuple[AsyncSession, Path],
) -> None:
    session, _ = pg_db_session
    await seed_demo_data(session)

    # Second run must be idempotent (0 duplicates added)
    data_dir = Path(__file__).resolve().parent.parent / "data"
    second_run = await import_researched_directory(session, data_dir=data_dir)
    assert second_run == {"listings": 0, "resources": 0}

    total_imported = int(
        (
            await session.execute(
                select(func.count(ServiceListing.id)).where(
                    ServiceListing.external_ref.is_not(None)
                )
            )
        ).scalar_one()
    )
    # 63 in GBV_services.csv + 29 non-overlapping in One-stop-centers.csv = 92
    assert total_imported == 92

    # Public endpoint exposes non-shelter HIGH, MEDIUM, and LOW listings with public addresses
    pub_resp = await pg_client.get("/api/v1/directory/listings", params={"limit": 200})
    assert pub_resp.status_code == 200
    pub_items = pub_resp.json()
    assert all(item["verification_status"] == "approved" for item in pub_items)
    assert any(item["external_ref"] == "ET-AA-03" for item in pub_items)
    assert any(item.get("confidence") in ("MEDIUM", "LOW") for item in pub_items)
    assert any(item["category"] == "one_stop_centre" for item in pub_items)
    # Every exposed listing with a city/region/host gets a non-empty public address_text
    assert all(item["address_text"] for item in pub_items if item.get("external_ref"))
    # Confidential shelter/safe-housing entry ET-TG-04 remains pending and hidden
    assert not any(item.get("external_ref") == "ET-TG-04" for item in pub_items)

    # Distance sorting without radius_km always returns nearest centers even from far away
    far_resp = await pg_client.get(
        "/api/v1/directory/listings",
        params={"lat": 14.3, "lng": 39.46, "limit": 200},
    )
    assert far_resp.status_code == 200
    far_items = far_resp.json()
    with_dist = [i for i in far_items if i["distance_km"] is not None]
    assert len(with_dist) >= 50
    assert with_dist == sorted(with_dist, key=lambda i: i["distance_km"])

    # Closed hotline 6388 must never appear in resources; 7711 EWLA must appear published
    res_resp = await pg_client.get("/api/v1/resources", params={"limit": 50})
    assert res_resp.status_code == 200
    res_titles = [r["title"]["text"] for r in res_resp.json()]
    assert any("7711" in t for t in res_titles)
    assert not any("6388" in t for t in res_titles)

    # MEDIUM hotlines are in pending_review, not public
    all_res = (await session.execute(select(Resource))).scalars().all()
    assert any(
        "7307" in r.title_i18n.get("en", "") and r.status == "pending_review"
        for r in all_res
    )
