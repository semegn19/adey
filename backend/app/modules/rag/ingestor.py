"""Idempotent RAG corpus ingestor & embedding backfill (FR-040)."""

import argparse
import asyncio
import hashlib
import json
import logging
from pathlib import Path
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import AsyncSessionLocal
from app.modules.rag.embed import embed_texts
from app.modules.rag.models import RagChunk
from app.modules.rag.schemas import RagIngestResponse

logger = logging.getLogger(__name__)

_DEFAULT_CORPUS = (
    Path(__file__).resolve().parent.parent.parent.parent / "data" / "rag" / "corpus_chunks.jsonl"
)


def _chunk_hash(rec: dict[str, Any]) -> str:
    payload = json.dumps(
        {
            "title": rec.get("title", ""),
            "category": rec.get("category", ""),
            "lang": rec.get("lang", "en"),
            "corpus_tier": rec.get("corpus_tier", ""),
            "authority_weight": rec.get("authority_weight", 1.0),
            "t4_caution": rec.get("t4_caution"),
            "translation_status": rec.get("translation_status"),
            "text": rec.get("text", ""),
        },
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


async def ingest_rag_corpus(
    db: AsyncSession,
    *,
    jsonl_path: Path | None = None,
    compute_embeddings: bool = True,
    batch_size: int = 64,
) -> RagIngestResponse:
    """Upsert audited corpus_chunks.jsonl rows into PGVector and backfill missing vectors."""
    path = jsonl_path or _DEFAULT_CORPUS
    if not path.is_file():
        raise FileNotFoundError(f"RAG corpus JSONL not found: {path}")

    records = [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    incoming_ids = {rec["chunk_id"] for rec in records}

    existing_rows = {
        row.chunk_id: row
        for row in (await db.execute(select(RagChunk))).scalars().all()
    }

    upserted = 0
    unchanged = 0
    for rec in records:
        cid = rec["chunk_id"]
        digest = _chunk_hash(rec)
        existing = existing_rows.get(cid)
        if existing is not None:
            if existing.content_sha256 == digest and existing.is_active:
                unchanged += 1
                continue
            existing.source_id = rec["source_id"]
            existing.title = str(rec["title"])[:400]
            existing.category = str(rec.get("category") or "general")[:64]
            existing.secondary_categories = list(rec.get("secondary_categories") or [])
            existing.lang = str(rec.get("lang") or "en")[:12]
            existing.corpus_tier = str(rec["corpus_tier"])[:32]
            existing.authority_weight = float(rec.get("authority_weight") or 1.0)
            existing.jurisdiction = str(rec.get("jurisdiction") or "Ethiopia")[:128]
            existing.publisher = str(rec.get("publisher") or "")[:300]
            existing.year = str(rec.get("year") or "")[:32]
            existing.currency = str(rec.get("currency") or "Current")[:64]
            existing.source_url = rec.get("source_url")
            existing.page_hint = rec.get("page_hint")
            existing.t4_caution = rec.get("t4_caution")
            existing.translation_status = rec.get("translation_status")
            existing.text = rec["text"]
            existing.content_sha256 = digest
            existing.is_active = True
            # Invalidate stale vector when text changes so backfill re-embeds it
            existing.embedding = None
            upserted += 1
        else:
            db.add(
                RagChunk(
                    chunk_id=cid,
                    source_id=rec["source_id"],
                    title=str(rec["title"])[:400],
                    category=str(rec.get("category") or "general")[:64],
                    secondary_categories=list(rec.get("secondary_categories") or []),
                    lang=str(rec.get("lang") or "en")[:12],
                    corpus_tier=str(rec["corpus_tier"])[:32],
                    authority_weight=float(rec.get("authority_weight") or 1.0),
                    jurisdiction=str(rec.get("jurisdiction") or "Ethiopia")[:128],
                    publisher=str(rec.get("publisher") or "")[:300],
                    year=str(rec.get("year") or "")[:32],
                    currency=str(rec.get("currency") or "Current")[:64],
                    source_url=rec.get("source_url"),
                    page_hint=rec.get("page_hint"),
                    t4_caution=rec.get("t4_caution"),
                    translation_status=rec.get("translation_status"),
                    text=rec["text"],
                    content_sha256=digest,
                    is_active=True,
                )
            )
            upserted += 1

    # Soft-deactivate chunks removed from audited JSONL (supersession hygiene)
    stale_ids = [
        cid for cid, row in existing_rows.items() if cid not in incoming_ids and row.is_active
    ]
    deactivated = 0
    if stale_ids:
        res = await db.execute(
            update(RagChunk).where(RagChunk.chunk_id.in_(stale_ids)).values(is_active=False)
        )
        deactivated = int(res.rowcount or 0)

    await db.commit()

    embedded = 0
    if compute_embeddings:
        while True:
            missing = list(
                (
                    await db.execute(
                        select(RagChunk)
                        .where(RagChunk.is_active.is_(True), RagChunk.embedding.is_(None))
                        .limit(batch_size)
                    )
                )
                .scalars()
                .all()
            )
            if not missing:
                break
            texts = [f"{row.title}\n{row.text}" for row in missing]
            vecs = await embed_texts(texts)
            if not vecs or len(vecs) != len(missing):
                logger.warning("Embedding backfill stopped early because embed_texts failed.")
                break
            for row, vec in zip(missing, vecs, strict=True):
                row.embedding = vec
            embedded += len(missing)
            await db.commit()

    total_active = int(
        (
            await db.execute(
                select(func.count(RagChunk.id)).where(RagChunk.is_active.is_(True))
            )
        ).scalar_one()
    )
    return RagIngestResponse(
        upserted_chunks=upserted,
        unchanged_chunks=unchanged,
        deactivated_chunks=deactivated,
        embedded_chunks=embedded,
        total_active_chunks=total_active,
    )


async def _cli_main(jsonl_path: Path | None, skip_embeddings: bool) -> None:
    async with AsyncSessionLocal() as session:
        res = await ingest_rag_corpus(
            session,
            jsonl_path=jsonl_path,
            compute_embeddings=not skip_embeddings,
        )
        print(res.model_dump_json(indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Ingest audited RAG corpus JSONL into pgvector.")
    parser.add_argument("--jsonl", type=Path, default=None)
    parser.add_argument("--skip-embeddings", action="store_true")
    args = parser.parse_args()
    asyncio.run(_cli_main(args.jsonl, args.skip_embeddings))
