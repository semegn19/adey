"""Build an audited, cleaned, citation-ready JSONL corpus for FR-040..FR-045 RAG ingestion.

Combines:
1. Curated 5-language survivor playbooks & T4 conflict/safety overrides.
2. Curated R01-R49 structured catalog summaries (including Scribd/portal-gated docs).
3. Cleaned primary PDF/HTML full texts from backend/data/raw_guidelines/extracted/.
4. Verified operational GBV clinics/OSCs & active hotlines (confidential shelters excluded).

Outputs:
- backend/data/rag/corpus_chunks.jsonl
- backend/data/rag/corpus_stats.json
"""

import argparse
import csv
import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

_PAGE_MARKER_RE = re.compile(r"^---\s*Page\s+(\d+)\s*---\s*$")
_ETHIOPIC_RE = re.compile(r"[\u1200-\u137F]")
_MOJIBAKE_TOKEN_RE = re.compile(
    r"\S*[Ø¤Ü‹›°±²³µ¶¹º¼½¾¿ÀÁÂÃÄÅÆÇÈÉÊËÌÍÎÏÐÑÒÓÔÕÖ×ØÙÚÛÜÝÞß]+\S*"
)

_T4_CAUTION_NOTES: dict[str, str] = {
    "R03": (
        "Update 'MoWCY' references to MoWSA; Oromifa p.7 requires Criminal Code Art. 629 review."
    ),
    "R04": "Use 2024-2026 pathways only; never expose confidential safe-house addresses.",
    "R07": (
        "Criminal Code Art. 597 trafficking updated by Proc. 1178/2020. "
        "Never log sexual-orientation data (Art. 629)."
    ),
    "R08": (
        "Applies ONLY in Addis Ababa and Dire Dawa; regional states use Regional Family Codes."
    ),
    "R09": "Labour Proc. 1156/2019 Sec. 3(2) EXCLUDES domestic workers and civil servants.",
    "R17": "Prioritize survivor safety and autonomy over any reconciliation/mediation provisions.",
    "R24": (
        "2016 ARV examples are superseded; refer to current FMOH clinicians for "
        "PEP (72h) and EC (120h)."
    ),
    "R25": (
        "Clinically dated (2014) but legally active under Criminal Code Art. 551 "
        "(3 working days; no police proof required)."
    ),
    "R37": "NNEDV Tech Safety app retired Jan 2025; link only to TechSafety.org web resources.",
    "R38": "Access Now helpline serves vetted CSOs/activists only, not general IPV survivors.",
}

_T4_OVERRIDES: list[dict[str, str]] = [
    {
        "id": "T4-CLINICAL-TIMELINES",
        "category": "C9",
        "title": "Post-Rape Clinical Windows & Outdated ARV Override",
        "text": (
            "Authoritative Ethiopia clinical timeline (2024-2026 GBV AoR Pathways & BMJ Open OSC "
            "studies): Seek medical care within 72 hours for HIV Post-Exposure Prophylaxis (PEP) "
            "and within 120 hours (5 days) for Emergency Contraception (EC). Under Criminal Code "
            "Art. 551(1) & FMOH Guidelines, safe abortion for rape/incest requires no police or "
            "court proof and must be provided within 3 working days. Do NOT recite 2016 ARV drug "
            "regimens (e.g., TDF+EFV from R24); refer to an Ethiopian hospital/OSC clinician."
        ),
    },
    {
        "id": "T4-LEGAL-SCOPE",
        "category": "C2",
        "title": "Ethiopian Family Code & Labour Proclamation Scope Guardrails",
        "text": (
            "1) Federal Revised Family Code (Proc. No. 213/2000) applies ONLY in Addis Ababa and "
            "Dire Dawa; users in Oromia, Amhara, Tigray, Sidama, Somali, and other regions fall "
            "under Regional Family Codes. 2) Labour Proclamation No. 1156/2019 protects private "
            "employees against sexual harassment (Art. 2(11), Art. 27, Art. 32), but Sec. 3(2) "
            "EXCLUDES domestic workers and civil servants—route them to the Criminal Code, Civil "
            "Service rules, or EWLA (7711). 3) Proc. No. 1178/2020 supersedes Proc. 909/2015."
        ),
    },
    {
        "id": "T4-CRISIS-REFERRAL-POLICY",
        "category": "C7",
        "title": "Verified Ethiopian Hotlines, Shelter Confidentiality & Limitation Rules",
        "text": (
            "Verified public helplines: EWLA National Toll-Free SGBV Legal Aid & Counseling "
            "Hotline 7711 (AM/OM/TI/EN); Ethiopian Red Cross Emergency Ambulance 907; UNHCR "
            "Ethiopia Addis Ababa GBV Call Centre 0905012823. Do NOT recommend closed/unverified "
            "6388 (Setaweet Alegnta). Never invent police shortcodes or publish confidential "
            "safe-house/shelter physical addresses (route to One-Stop Centers, MoWSA Bureaus, or "
            "7711 for consent-based referral). Distinguish general information from professional "
            "legal, medical, or emergency dispatch advice (FR-043, FR-106)."
        ),
    },
]

_REDACTION_LINE = (
    "[2016 ARV regimen redacted per clinical currency review — "
    "consult a current FMOH clinician for PEP within 72 hours]"
)


def _detect_lang(text: str, *, fallback: str = "en") -> str:
    eth_count = len(_ETHIOPIC_RE.findall(text[:3000]))
    sample_low = text[:2000].lower()
    if "gidaayat" in sample_low or "ግዳያት" in text[:1500] or "ብኸመይ" in text[:1500]:
        return "ti"
    if eth_count > 30:
        if any(tok in text[:3000] for tok in ("ብኸመይ", "ንምድጋፍ", "ዝበፅሖም")):
            return "ti"
        return "am"
    if any(tok in sample_low for tok in ("sida loo", "dhibanayaasha", "rabshadaha")):
        return "so"
    if any(tok in sample_low for tok in ("baraaramtoota", "akkata", "qajeelcha", "oromiffa")):
        return "om"
    return fallback


def _clean_extracted_text(res_id: str, raw_text: str) -> str:
    if res_id == "R07":
        marker = re.search(r"Article 1\.\-\s*Object", raw_text)
        if marker:
            raw_text = raw_text[marker.start() :]

    lines_out: list[str] = []
    skip_country_block = False
    arv_tokens = ("EFV", "Efavirenz", "TDF", "3TC", "AZT", "Zidovudine")
    for line in raw_text.splitlines():
        s = line.strip()
        if not s or "/ETHIOPIC_SYLLABLE" in s:
            continue
        if s == "Afghanistan":
            skip_country_block = True
            continue
        if skip_country_block:
            if len(s) < 35 and s[0].isupper() and " " not in s[:4]:
                if s in ("Zimbabwe", "United States", "Zambia"):
                    skip_country_block = False
                continue
            skip_country_block = False

        cleaned = _MOJIBAKE_TOKEN_RE.sub("", s)
        cleaned = re.sub(r"\s{2,}", " ", cleaned).strip()
        if not cleaned or len(cleaned) <= 2:
            continue

        if res_id == "R24" and any(drug in cleaned for drug in arv_tokens):
            cleaned = _REDACTION_LINE

        lines_out.append(cleaned)

    text = "\n".join(lines_out)
    text = re.sub(
        r"(\[2016 ARV regimen redacted[^\]]+\]\n?){2,}",
        f"{_REDACTION_LINE}\n",
        text,
    )
    return text


def _chunk_text(
    text: str,
    *,
    max_chars: int = 1200,
    overlap_chars: int = 150,
) -> list[tuple[str, str | None]]:
    """Split cleaned text into overlapping chunks while tracking page hints."""
    paragraphs = [p.strip() for p in re.split(r"\n+", text) if p.strip()]
    chunks: list[tuple[str, str | None]] = []
    current_parts: list[str] = []
    current_len = 0
    current_page: str | None = None
    chunk_start_page: str | None = None

    for para in paragraphs:
        pm = _PAGE_MARKER_RE.match(para)
        if pm:
            current_page = f"p.{pm.group(1)}"
            if chunk_start_page is None:
                chunk_start_page = current_page
            continue

        if current_len + len(para) + 1 > max_chars and current_parts:
            joined = "\n".join(current_parts)
            chunks.append((joined, chunk_start_page or current_page))
            tail = joined[-overlap_chars:].strip()
            current_parts = [tail] if tail else []
            current_len = len(tail)
            chunk_start_page = current_page

        if chunk_start_page is None:
            chunk_start_page = current_page
        current_parts.append(para)
        current_len += len(para) + 1

    if current_parts:
        final_txt = "\n".join(current_parts).strip()
        if len(final_txt) >= 80:
            chunks.append((final_txt, chunk_start_page or current_page))
    return chunks


def build_rag_corpus(*, data_dir: Path) -> dict[str, Any]:
    rag_dir = data_dir / "rag"
    rag_dir.mkdir(parents=True, exist_ok=True)
    out_jsonl = rag_dir / "corpus_chunks.jsonl"
    out_stats = rag_dir / "corpus_stats.json"

    records: list[dict[str, Any]] = []
    tier_counts: dict[str, int] = {}
    lang_counts: dict[str, int] = {}

    def _add_record(rec: dict[str, Any]) -> None:
        records.append(rec)
        tier = rec["corpus_tier"]
        lang = rec["lang"]
        tier_counts[tier] = tier_counts.get(tier, 0) + 1
        lang_counts[lang] = lang_counts.get(lang, 0) + 1

    # 1. T4 Safety & Conflict Overrides
    for ov in _T4_OVERRIDES:
        _add_record(
            {
                "chunk_id": ov["id"],
                "source_id": ov["id"],
                "title": ov["title"],
                "category": ov["category"],
                "secondary_categories": [],
                "lang": "en",
                "corpus_tier": "curated_override",
                "authority_weight": 1.5,
                "jurisdiction": "Ethiopia",
                "publisher": "BRUH-Enat Audited Safety Rules (T4)",
                "year": "2026",
                "currency": "Current",
                "source_url": None,
                "page_hint": "T4",
                "t4_caution": None,
                "text": f"{ov['title']}\n{ov['text']}",
            }
        )

    # 2. Curated 5-language Survivor Playbooks & Catalog Summaries
    curated_dir = data_dir / "curated"
    if curated_dir.is_dir():
        for jpath in sorted(curated_dir.glob("*.json")):
            items = json.loads(jpath.read_text(encoding="utf-8"))
            for item in items:
                ext_ref = item["external_ref"]
                if item.get("status") == "withdrawn":
                    continue
                is_playbook = ext_ref.startswith("GUIDE-")
                links = item.get("external_links") or []
                first_url = links[0]["url"] if links else None
                review_map = item.get("translation_review_status") or {}
                tier_label = "curated_playbook" if is_playbook else "curated_metadata"
                for lang in ("en", "am", "om", "ti", "so"):
                    title_l = (item.get("title_i18n") or {}).get(lang)
                    summary_l = (item.get("summary_i18n") or {}).get(lang)
                    body_l = (item.get("body_i18n") or {}).get(lang)
                    if not (title_l and (body_l or summary_l)):
                        continue
                    combined = "\n".join(p for p in (title_l, summary_l, body_l) if p)
                    _add_record(
                        {
                            "chunk_id": f"{ext_ref}::summary::{lang}",
                            "source_id": ext_ref,
                            "title": title_l,
                            "category": item["category"],
                            "secondary_categories": item.get("tags", []),
                            "lang": lang,
                            "corpus_tier": tier_label,
                            "authority_weight": 1.35 if is_playbook else 1.15,
                            "jurisdiction": "Ethiopia",
                            "publisher": item.get("source_provenance", ""),
                            "year": "2025-2026",
                            "currency": "Current",
                            "source_url": first_url,
                            "page_hint": None,
                            "t4_caution": _T4_CAUTION_NOTES.get(ext_ref),
                            "translation_status": review_map.get(lang, "needs_review"),
                            "text": combined,
                        }
                    )

    # 3. Cleaned full-text PDFs/HTMLs from guidelines_manifest.json (Suitability i & ii ONLY)
    manifest_path = data_dir / "guidelines_manifest.json"
    if manifest_path.is_file():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        for res in manifest.get("resources", []):
            res_id = res["id"]
            suit = res.get("suitability", "")
            if not (suit.startswith("(i)") or suit.startswith("(ii)")):
                continue
            raw_sec = res.get("secondary_categories") or ""
            sec_cats = [c.strip() for c in raw_sec.split(";") if c.strip()]
            for f_idx, fetch in enumerate(res.get("fetches", []), start=1):
                if fetch.get("status") not in ("downloaded_pdf", "downloaded_html"):
                    continue
                text_rel = fetch.get("text_path")
                if not text_rel:
                    continue
                txt_file = data_dir / Path(text_rel)
                if not txt_file.is_file():
                    continue
                chars = fetch.get("extracted_chars") or 0
                if fetch["status"] == "downloaded_html" and chars < 12000:
                    continue

                raw_txt = txt_file.read_text(encoding="utf-8", errors="ignore")
                cleaned = _clean_extracted_text(res_id, raw_txt)
                if len(cleaned) < 250:
                    continue
                lang = _detect_lang(cleaned)
                chunks = _chunk_text(cleaned)
                for c_idx, (chunk_txt, page_hint) in enumerate(chunks, start=1):
                    caution = _T4_CAUTION_NOTES.get(res_id)
                    header = f"[{res_id}: {res['title']}]"
                    if caution:
                        header += f"\n[Caution: {caution}]"
                    _add_record(
                        {
                            "chunk_id": f"{res_id}_{f_idx}::{c_idx:04d}",
                            "source_id": res_id,
                            "title": res["title"],
                            "category": res.get("primary_category", ""),
                            "secondary_categories": sec_cats,
                            "lang": lang,
                            "corpus_tier": "primary_document",
                            "authority_weight": 1.0,
                            "jurisdiction": res.get("jurisdiction", "Ethiopia"),
                            "publisher": res.get("publisher", ""),
                            "year": res.get("year", ""),
                            "currency": res.get("currency", ""),
                            "source_url": fetch["url"],
                            "page_hint": page_hint,
                            "t4_caution": caution,
                            "text": f"{header}\n{chunk_txt}",
                        }
                    )

    # 4. Verified operational public clinics & OSCs (confidential shelters excluded)
    seen_services: set[str] = set()
    for csv_name in ("GBV_services.csv", "One-stop-centers.csv"):
        csv_path = data_dir / csv_name
        if not csv_path.is_file():
            continue
        with csv_path.open("r", encoding="utf-8", newline="") as fh:
            for row in csv.DictReader(fh):
                norm = {k.strip().lower(): (v or "").strip() for k, v in row.items() if k}
                name = norm.get("name") or norm.get("center name") or ""
                if not name:
                    continue
                svc_type = (norm.get("service_type") or "").lower()
                if "safe house" in name.lower() or "shelter" in name.lower() or svc_type == "s5":
                    continue
                conf = norm.get("confidence", "").upper()
                op_st = norm.get("status", "").lower()
                if conf != "HIGH" or op_st != "operational":
                    continue
                key = re.sub(r"\s+", " ", name.lower())
                if key in seen_services:
                    continue
                seen_services.add(key)
                region = norm.get("region", "")
                city = norm.get("city") or norm.get("city/town") or ""
                phone = norm.get("public_phone") or norm.get("public phone") or ""
                services = norm.get("services", "")
                summary = (
                    f"Verified Operational Service: {name} | Region: {region} | City: {city} | "
                    f"Public Phone: {phone or 'Not listed'} | Services: {services}"
                )
                _add_record(
                    {
                        "chunk_id": f"SVC::{len(seen_services):04d}",
                        "source_id": norm.get("id") or f"OSC-{len(seen_services)}",
                        "title": name,
                        "category": "C6",
                        "secondary_categories": [],
                        "lang": "en",
                        "corpus_tier": "verified_directory",
                        "authority_weight": 1.25,
                        "jurisdiction": f"Ethiopia - {region}",
                        "publisher": "Verified GBV Services Directory",
                        "year": "2026",
                        "currency": "Current",
                        "source_url": None,
                        "page_hint": None,
                        "t4_caution": None,
                        "text": summary,
                    }
                )

    with out_jsonl.open("w", encoding="utf-8") as fh:
        for rec in records:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")

    stats = {
        "generated_at": datetime.now(UTC).isoformat(),
        "total_chunks": len(records),
        "unique_sources": len({r["source_id"] for r in records}),
        "by_tier": dict(sorted(tier_counts.items())),
        "by_lang": dict(sorted(lang_counts.items())),
        "output_file": str(out_jsonl.relative_to(data_dir.parent)),
        "size_bytes": out_jsonl.stat().st_size,
    }
    out_stats.write_text(json.dumps(stats, indent=2, ensure_ascii=False), encoding="utf-8")
    return stats


def main() -> None:
    parser = argparse.ArgumentParser(description="Build audited RAG corpus JSONL.")
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=Path(__file__).resolve().parent.parent / "data",
    )
    args = parser.parse_args()
    stats = build_rag_corpus(data_dir=args.data_dir)
    print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    main()
