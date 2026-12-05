"""Incremental importer for curated 5-language GBV playbooks and researched guidelines."""

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.resources.models import Resource

_CURATED_FILES = (
    "playbooks_and_tier_i.json",
    "batch1_local_guidelines.json",
    "batch2_crosscutting_guidelines.json",
)


def _merge_missing_i18n(
    existing: dict[str, Any] | None,
    incoming: dict[str, Any] | None,
) -> tuple[dict[str, Any], bool]:
    merged = dict(existing or {})
    changed = False
    for lang, val in (incoming or {}).items():
        if val and not (merged.get(lang) or "").strip():
            merged[lang] = val
            changed = True
    return merged, changed


async def import_curated_guidelines_and_playbooks(
    db: AsyncSession,
    *,
    data_dir: Path | None = None,
) -> int:
    """Idempotently import all curated playbooks and guidelines from backend/data/curated/."""
    root = data_dir or (Path(__file__).resolve().parent.parent.parent.parent / "data")
    curated_dir = root / "curated"
    if not curated_dir.is_dir():
        return 0

    existing_rows = (await db.execute(select(Resource))).scalars().all()
    by_ref: dict[str, Resource] = {
        r.external_ref: r for r in existing_rows if r.external_ref
    }
    by_title: dict[str, Resource] = {
        r.title_i18n["en"]: r
        for r in existing_rows
        if isinstance(r.title_i18n, dict) and r.title_i18n.get("en")
    }

    verified_ts = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
    imported = 0

    for filename in _CURATED_FILES:
        json_path = curated_dir / filename
        if not json_path.is_file():
            continue
        items: list[dict[str, Any]] = json.loads(json_path.read_text(encoding="utf-8"))
        for item in items:
            ext_ref = item["external_ref"]
            title_en = item["title_i18n"].get("en", "")
            existing = by_ref.get(ext_ref) or (by_title.get(title_en) if title_en else None)
            if existing is not None:
                t_merged, t_changed = _merge_missing_i18n(existing.title_i18n, item["title_i18n"])
                s_merged, s_changed = _merge_missing_i18n(existing.summary_i18n, item["summary_i18n"])
                b_merged, b_changed = _merge_missing_i18n(existing.body_i18n, item["body_i18n"])
                r_merged, r_changed = _merge_missing_i18n(
                    existing.translation_review_status,
                    item.get("translation_review_status"),
                )
                if t_changed:
                    existing.title_i18n = t_merged
                if s_changed:
                    existing.summary_i18n = s_merged
                if b_changed:
                    existing.body_i18n = b_merged
                if r_changed:
                    existing.translation_review_status = r_merged
                continue

            status = item.get("status", "published")
            row = Resource(
                external_ref=ext_ref,
                category=item["category"],
                title_i18n=item["title_i18n"],
                summary_i18n=item["summary_i18n"],
                body_i18n=item["body_i18n"],
                translation_review_status=item.get(
                    "translation_review_status",
                    {"en": "human_reviewed"},
                ),
                contacts=item.get("contacts", []),
                external_links=item.get("external_links", []),
                tags=item.get("tags", []),
                source_provenance=item["source_provenance"][:255],
                source_type=item.get("source_type", "curated"),
                status=status,
                last_verified_at=verified_ts if status == "published" else None,
            )
            db.add(row)
            by_ref[ext_ref] = row
            if title_en:
                by_title[title_en] = row
            imported += 1

    await db.flush()
    return imported
