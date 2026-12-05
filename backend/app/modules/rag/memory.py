"""Hybrid PGVector + PostgreSQL TSVECTOR + Authority-Weighted RRF retrieval (FR-040)."""

import logging
import re
from dataclasses import dataclass

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.directory.models import ServiceListing
from app.modules.rag.embed import embed_query
from app.modules.rag.models import RagChunk

logger = logging.getLogger(__name__)

_TOKEN_RE = re.compile(r"[\w\u1200-\u137F]{2,}", re.UNICODE)
_STOPWORDS = frozenset(
    {
        "the",
        "and",
        "for",
        "with",
        "from",
        "that",
        "this",
        "what",
        "when",
        "where",
        "which",
        "how",
        "can",
        "you",
        "are",
        "was",
        "were",
        "have",
        "has",
        "not",
        "but",
        "about",
        "into",
        "your",
        "they",
        "them",
        "who",
        "does",
        "did",
    }
)
_DIRECTORY_INTENT_RE = re.compile(
    r"\b(clinic|hospital|center|centre|one[- ]stop|osc|police|legal aid|ewla|hotline|"
    r"helpline|phone|number|call|support near|service|where can i go|addis|adama|hawassa|"
    r"bahir dar|mekelle|dire dawa|jimma|gondar|jijiga|dessie|shashamane|nekemte|bishoftu|"
    r"arba minch|semera|assosa|gambela|harar|oromia|amhara|tigray|sidama|somali)\b|"
    r"(ሆስፒታል|ማዕከል|ስልክ|እርዳታ|ፖሊስ|አዲስ አበባ)|"
    r"(hospitaala|buufata|bilbila|wiirtuu|isbitaal)",
    re.IGNORECASE,
)


@dataclass(slots=True)
class DirectoryHit:
    """Verified operational service point from live PostgreSQL directory."""

    name: str
    region: str
    city: str | None
    category: str
    phones: list[str]
    services_summary: str | None


@dataclass(slots=True)
class RetrievalResult:
    """Combined hybrid chunk hits, pinned T4 overrides, and live directory matches."""

    chunks: list[RagChunk]
    t4_overrides: list[RagChunk]
    directory_hits: list[DirectoryHit]


def build_or_tsquery(query: str) -> str:
    """Build a safe PostgreSQL OR tsquery string across Latin and Ethiopic scripts."""
    tokens = [
        tok.lower()
        for tok in _TOKEN_RE.findall(query or "")
        if tok.lower() not in _STOPWORDS and "'" not in tok and ":" not in tok
    ]
    deduped = list(dict.fromkeys(tokens))[:16]
    return " | ".join(deduped)


async def _fts_rank_ids(
    db: AsyncSession,
    query: str,
    *,
    lang: str,
    pool: int = 30,
) -> list[str]:
    ts_expr = build_or_tsquery(query)
    if not ts_expr:
        return []
    try:
        tsq = func.to_tsquery("simple", ts_expr)
        stmt = (
            select(RagChunk.chunk_id)
            .where(
                RagChunk.is_active.is_(True),
                RagChunk.text_tsv.op("@@")(tsq),
                or_(
                    RagChunk.lang.in_([lang, "en"]),
                    RagChunk.corpus_tier == "curated_override",
                ),
            )
            .order_by(
                (func.ts_rank_cd(RagChunk.text_tsv, tsq) * RagChunk.authority_weight).desc()
            )
            .limit(pool)
        )
        return list((await db.execute(stmt)).scalars().all())
    except Exception:
        logger.debug("OR tsquery failed for %r; falling back to plainto_tsquery", query)
        tsq = func.plainto_tsquery("simple", query)
        stmt = (
            select(RagChunk.chunk_id)
            .where(RagChunk.is_active.is_(True), RagChunk.text_tsv.op("@@")(tsq))
            .order_by(func.ts_rank_cd(RagChunk.text_tsv, tsq).desc())
            .limit(pool)
        )
        return list((await db.execute(stmt)).scalars().all())


async def _vector_rank_ids(
    db: AsyncSession,
    query_vec: list[float],
    *,
    lang: str,
    pool: int = 30,
) -> list[str]:
    distance = RagChunk.embedding.cosine_distance(query_vec)
    stmt = (
        select(RagChunk.chunk_id)
        .where(
            RagChunk.is_active.is_(True),
            RagChunk.embedding.is_not(None),
            or_(
                RagChunk.lang.in_([lang, "en"]),
                RagChunk.corpus_tier == "curated_override",
            ),
        )
        .order_by(distance.asc())
        .limit(pool)
    )
    return list((await db.execute(stmt)).scalars().all())


async def fetch_t4_overrides(db: AsyncSession) -> list[RagChunk]:
    """Load all active T4 safety/clinical/legal override chunks."""
    stmt = (
        select(RagChunk)
        .where(
            RagChunk.is_active.is_(True),
            RagChunk.corpus_tier == "curated_override",
        )
        .order_by(RagChunk.chunk_id.asc())
    )
    return list((await db.execute(stmt)).scalars().all())


async def search_live_directory(
    db: AsyncSession,
    *,
    queries: list[str],
    region: str | None = None,
    limit: int = 5,
) -> list[DirectoryHit]:
    """Query approved non-shelter support listings when user asks where to get help."""
    combined = " ".join(queries)
    if not region and not _DIRECTORY_INTENT_RE.search(combined):
        return []

    stmt = select(ServiceListing).where(ServiceListing.verification_status == "approved")
    if region:
        stmt = stmt.where(ServiceListing.region.ilike(f"%{region.strip()}%"))

    rows = list((await db.execute(stmt.limit(120))).scalars().all())
    tokens = [t.lower() for t in _TOKEN_RE.findall(combined) if t.lower() not in _STOPWORDS]
    scored: list[tuple[int, ServiceListing]] = []
    for row in rows:
        name_en = str((row.name_i18n or {}).get("en") or "")
        # Never expose confidential safe houses or shelters (T4-CRISIS-REFERRAL-POLICY)
        lowered_name = name_en.lower()
        if "safe house" in lowered_name or "shelter" in lowered_name:
            continue
        haystack = " ".join(
            [
                name_en,
                row.region or "",
                row.city or "",
                row.category or "",
                row.services_summary or "",
            ]
        ).lower()
        hits = sum(1 for tok in tokens if tok in haystack)
        if region and row.region and region.strip().lower() in row.region.lower():
            hits += 3
        if row.availability_verified:
            hits += 1
        if hits > 0 or region:
            scored.append((hits, row))

    scored.sort(key=lambda pair: pair[0], reverse=True)
    out: list[DirectoryHit] = []
    for _, row in scored[:limit]:
        phones: list[str] = []
        for entry in row.phone_numbers or []:
            if isinstance(entry, dict) and entry.get("number"):
                phones.append(str(entry["number"]).strip())
            elif isinstance(entry, str) and entry.strip():
                phones.append(entry.strip())
        out.append(
            DirectoryHit(
                name=str((row.name_i18n or {}).get("en") or row.region),
                region=row.region,
                city=row.city,
                category=row.category,
                phones=phones,
                services_summary=row.services_summary,
            )
        )
    return out


async def hybrid_search(
    db: AsyncSession,
    *,
    queries: list[str],
    lang: str,
    region: str | None = None,
    limit: int = 12,
    rrf_k: int = 60,
    pool: int = 30,
) -> RetrievalResult:
    """Run PGVector + TSVECTOR hybrid search fused with authority-weighted RRF."""
    clean_queries = [q.strip() for q in queries if q and q.strip()]
    rrf_scores: dict[str, float] = {}

    def _accumulate(ranked_ids: list[str], weight: float = 1.0) -> None:
        for rank_idx, cid in enumerate(ranked_ids):
            rrf_scores[cid] = rrf_scores.get(cid, 0.0) + weight / (rrf_k + rank_idx)

    # 1. Full-text search across original & English-expanded queries
    for idx, q in enumerate(clean_queries):
        fts_ids = await _fts_rank_ids(db, q, lang=lang, pool=pool)
        _accumulate(fts_ids, weight=1.0 if idx == 0 else 0.9)

    # 2. Dense multilingual vector search (PGVector cosine distance)
    for idx, q in enumerate(clean_queries[:2]):
        qvec = await embed_query(q)
        if qvec is not None:
            vec_ids = await _vector_rank_ids(db, qvec, lang=lang, pool=pool)
            _accumulate(vec_ids, weight=1.15 if idx == 0 else 0.95)

    t4_overrides = await fetch_t4_overrides(db)
    directory_hits = await search_live_directory(db, queries=clean_queries, region=region)

    if not rrf_scores:
        return RetrievalResult(chunks=[], t4_overrides=t4_overrides, directory_hits=directory_hits)

    # Hydrate candidate rows and apply authority_weight + language-match boost
    top_ids = sorted(rrf_scores.keys(), key=lambda cid: rrf_scores[cid], reverse=True)[: pool * 2]
    chunks_by_id = {
        ch.chunk_id: ch
        for ch in (
            await db.execute(select(RagChunk).where(RagChunk.chunk_id.in_(top_ids)))
        )
        .scalars()
        .all()
    }

    scored_chunks: list[tuple[float, RagChunk]] = []
    for cid, base_score in rrf_scores.items():
        ch = chunks_by_id.get(cid)
        if ch is None:
            continue
        lang_boost = 1.15 if ch.lang == lang else 1.0
        final_score = base_score * ch.authority_weight * lang_boost
        scored_chunks.append((final_score, ch))

    scored_chunks.sort(key=lambda pair: pair[0], reverse=True)
    return RetrievalResult(
        chunks=[ch for _, ch in scored_chunks[:limit]],
        t4_overrides=t4_overrides,
        directory_hits=directory_hits,
    )
