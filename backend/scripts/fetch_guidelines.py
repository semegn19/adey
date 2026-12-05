"""Fetch and extract Suitability (i) and (ii) resources from guidelines_resources.csv.

Outputs:
- Downloaded raw files: backend/data/raw_guidelines/files/
- Extracted plain text: backend/data/raw_guidelines/extracted/
- Structured audit manifest: backend/data/guidelines_manifest.json
"""

import argparse
import asyncio
import csv
import hashlib
import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup
from pypdf import PdfReader

_ESCAPE_RE = re.compile(r"\\([:_|\.&\-()*#\[\]])")


def _unescape_md(val: str) -> str:
    return _ESCAPE_RE.sub(r"\1", val).strip()


def _is_challenge_or_gate(html_text: str) -> bool:
    lower = html_text[:4000].lower()
    markers = (
        "just a moment...",
        "cf-browser-verification",
        "enable javascript and cookies to continue",
        "g-recaptcha",
        "hcaptcha",
    )
    return any(m in lower for m in markers)


def _extract_pdf_text(pdf_path: Path) -> tuple[str, int]:
    reader = PdfReader(str(pdf_path))
    parts: list[str] = []
    for idx, page in enumerate(reader.pages, start=1):
        txt = (page.extract_text() or "").strip()
        if txt:
            parts.append(f"--- Page {idx} ---\n{txt}")
    return "\n\n".join(parts), len(reader.pages)


def _extract_html_text_and_pdf_links(
    html_bytes: bytes,
    *,
    base_url: str,
) -> tuple[str, list[str]]:
    soup = BeautifulSoup(html_bytes, "html.parser")
    pdf_links: list[str] = []
    for anchor in soup.find_all("a", href=True):
        href = str(anchor["href"]).strip()
        full = urljoin(base_url, href)
        if ".pdf" in full.lower() and full not in pdf_links:
            pdf_links.append(full)

    for tag in soup(["script", "style", "noscript", "svg"]):
        tag.decompose()
    text = "\n".join(line.strip() for line in soup.get_text("\n").splitlines() if line.strip())
    return text, pdf_links[:15]


def _filter_discovered_pdfs(res_id: str, pdf_links: list[str]) -> list[str]:
    """Keep relevant direct attachments discovered on ReliefWeb/MoJ landing pages."""
    if res_id == "R03":
        return [u for u in pdf_links if "reliefweb.int/attachments/" in u]
    if res_id == "R04":
        return [u for u in pdf_links if "reliefweb.int/attachments/" in u]
    if res_id == "R11":
        return [u for u in pdf_links if "1185" in u]
    if res_id == "R18":
        return [u for u in pdf_links if "reliefweb.int/attachments/" in u]
    if res_id == "R45":
        return [u for u in pdf_links if "reliefweb.int/attachments/" in u]
    return []


async def _fetch_single_url(
    client: httpx.AsyncClient,
    sem: asyncio.Semaphore,
    *,
    res_id: str,
    idx: int | str,
    url: str,
    files_dir: Path,
    extracted_dir: Path,
    refresh: bool = False,
) -> dict[str, Any]:
    parsed = urlparse(url)
    host = parsed.netloc.lower()
    if "scribd.com" in host:
        return {
            "url": url,
            "status": "scribd_login_gated",
            "note": "Requires official MoWSA/UNFPA direct PDF in Batch 3.",
        }

    existing_pdf = files_dir / f"{res_id}_{idx}.pdf"
    existing_txt = extracted_dir / f"{res_id}_{idx}.txt"
    if not refresh and existing_pdf.is_file():
        if existing_txt.is_file():
            text = existing_txt.read_text(encoding="utf-8")
            page_count = text.count("--- Page ") or 1
        else:
            text, page_count = await asyncio.wait_for(
                asyncio.to_thread(_extract_pdf_text, existing_pdf),
                timeout=180.0,
            )
            existing_txt.write_text(text, encoding="utf-8")
        raw = existing_pdf.read_bytes()
        needs_ocr = page_count > 0 and len(text.strip()) < 200
        return {
            "url": url,
            "status": "downloaded_pdf_needs_ocr" if needs_ocr else "downloaded_pdf",
            "http_status": 200,
            "bytes": len(raw),
            "sha256": hashlib.sha256(raw).hexdigest(),
            "page_count": page_count,
            "extracted_chars": len(text),
            "file_path": str(existing_pdf.relative_to(files_dir.parent.parent)),
            "text_path": str(existing_txt.relative_to(files_dir.parent.parent)),
        }

    existing_html = files_dir / f"{res_id}_{idx}.html"
    if not refresh and existing_html.is_file() and existing_txt.is_file():
        raw = existing_html.read_bytes()
        text, pdf_links = _extract_html_text_and_pdf_links(raw, base_url=url)
        return {
            "url": url,
            "final_url": url,
            "status": "downloaded_html",
            "http_status": 200,
            "bytes": len(raw),
            "sha256": hashlib.sha256(raw).hexdigest(),
            "extracted_chars": len(text),
            "discovered_pdf_links": pdf_links,
            "file_path": str(existing_html.relative_to(files_dir.parent.parent)),
            "text_path": str(existing_txt.relative_to(files_dir.parent.parent)),
        }

    async with sem:
        try:
            resp = await asyncio.wait_for(client.get(url), timeout=35.0)
        except Exception as exc:
            print(f"[{res_id}_{idx}] ERR {type(exc).__name__}: {url}", flush=True)
            return {
                "url": url,
                "status": "request_error",
                "error": f"{type(exc).__name__}: {exc}",
            }

    ct = (resp.headers.get("content-type") or "").lower()
    if resp.status_code >= 400:
        return {
            "url": url,
            "status": "http_error",
            "http_status": resp.status_code,
            "content_type": ct,
        }

    raw = resp.content
    sha256 = hashlib.sha256(raw).hexdigest()
    is_pdf = ("application/pdf" in ct) or raw[:5] == b"%PDF-"

    if is_pdf:
        pdf_path = files_dir / f"{res_id}_{idx}.pdf"
        txt_path = extracted_dir / f"{res_id}_{idx}.txt"
        pdf_path.write_bytes(raw)
        try:
            text, page_count = await asyncio.wait_for(
                asyncio.to_thread(_extract_pdf_text, pdf_path),
                timeout=180.0,
            )
            txt_path.write_text(text, encoding="utf-8")
            needs_ocr = page_count > 0 and len(text.strip()) < 200
            status_val = "downloaded_pdf_needs_ocr" if needs_ocr else "downloaded_pdf"
            print(f"[{res_id}_{idx}] {status_val} ({page_count}p, {len(text)}c)", flush=True)
            return {
                "url": url,
                "status": status_val,
                "http_status": resp.status_code,
                "bytes": len(raw),
                "sha256": sha256,
                "page_count": page_count,
                "extracted_chars": len(text),
                "file_path": str(pdf_path.relative_to(files_dir.parent.parent)),
                "text_path": str(txt_path.relative_to(files_dir.parent.parent)),
            }
        except Exception as exc:
            return {
                "url": url,
                "status": "pdf_parse_error",
                "http_status": resp.status_code,
                "bytes": len(raw),
                "sha256": sha256,
                "file_path": str(pdf_path.relative_to(files_dir.parent.parent)),
                "error": f"{type(exc).__name__}: {exc}",
            }

    # HTML / Web page
    html_sample = raw[:8000].decode("utf-8", errors="ignore")
    if _is_challenge_or_gate(html_sample):
        return {
            "url": url,
            "status": "blocked_bot_challenge",
            "http_status": resp.status_code,
            "content_type": ct,
        }

    html_path = files_dir / f"{res_id}_{idx}.html"
    txt_path = extracted_dir / f"{res_id}_{idx}.txt"
    html_path.write_bytes(raw)
    text, pdf_links = _extract_html_text_and_pdf_links(raw, base_url=str(resp.url))
    txt_path.write_text(text, encoding="utf-8")
    return {
        "url": url,
        "final_url": str(resp.url),
        "status": "downloaded_html",
        "http_status": resp.status_code,
        "bytes": len(raw),
        "sha256": sha256,
        "extracted_chars": len(text),
        "discovered_pdf_links": pdf_links,
        "file_path": str(html_path.relative_to(files_dir.parent.parent)),
        "text_path": str(txt_path.relative_to(files_dir.parent.parent)),
    }


def _load_catalog_rows(csv_path: Path) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    with csv_path.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        for raw_row in reader:
            cleaned = {_unescape_md(k): _unescape_md(v or "") for k, v in raw_row.items() if k}
            rows.append(cleaned)
    return rows


async def run_fetch(*, data_dir: Path, include_tier_iii: bool = False) -> dict[str, Any]:
    csv_path = data_dir / "guidelines_resources.csv"
    raw_root = data_dir / "raw_guidelines"
    files_dir = raw_root / "files"
    extracted_dir = raw_root / "extracted"
    files_dir.mkdir(parents=True, exist_ok=True)
    extracted_dir.mkdir(parents=True, exist_ok=True)

    catalog = _load_catalog_rows(csv_path)
    sem = asyncio.Semaphore(8)
    headers = {
        "User-Agent": (
            "BRUH-Enat-CorpusAudit/0.1 (Ethiopia GBV research verification; contact admin)"
        )
    }

    resources_out: list[dict[str, Any]] = []
    status_counts: dict[str, int] = {}

    async with httpx.AsyncClient(
        headers=headers,
        follow_redirects=True,
        timeout=httpx.Timeout(20.0, connect=8.0),
    ) as client:
        all_tasks: list[tuple[dict[str, Any], asyncio.Task[dict[str, Any]]]] = []
        for row in catalog:
            res_id = row["ID"]
            suitability = row.get("Suitability", "")
            urls = [u.strip() for u in row.get("Primary_URLs", "").split(" | ") if u.strip()]

            should_fetch = suitability.startswith("(i)") or suitability.startswith("(ii)")
            if include_tier_iii and suitability.startswith("(iii)"):
                should_fetch = True

            entry: dict[str, Any] = {
                "id": res_id,
                "title": row.get("Title", ""),
                "primary_category": row.get("Primary_Category", ""),
                "secondary_categories": row.get("Secondary_Categories", ""),
                "origin": row.get("Origin", ""),
                "jurisdiction": row.get("Jurisdiction", ""),
                "publisher": row.get("Publisher", ""),
                "year": row.get("Year", ""),
                "languages": row.get("Languages", ""),
                "license": row.get("License", ""),
                "reliability_tier": row.get("Reliability_Tier", ""),
                "currency": row.get("Currency", ""),
                "suitability": suitability,
                "confidence": row.get("Confidence", ""),
                "fetches": [],
            }

            if not should_fetch:
                reason = (
                    "excluded_not_recommended"
                    if suitability.startswith("(iv)")
                    else "skipped_reference_only"
                )
                entry["skip_reason"] = reason
                status_counts[reason] = status_counts.get(reason, 0) + 1
                resources_out.append(entry)
                continue

            resources_out.append(entry)
            for idx, u in enumerate(urls, start=1):
                task = asyncio.create_task(
                    _fetch_single_url(
                        client,
                        sem,
                        res_id=res_id,
                        idx=idx,
                        url=u,
                        files_dir=files_dir,
                        extracted_dir=extracted_dir,
                    )
                )
                all_tasks.append((entry, task))

        if all_tasks:
            results = await asyncio.gather(*(t for _, t in all_tasks))
            followup_tasks: list[tuple[dict[str, Any], asyncio.Task[dict[str, Any]]]] = []
            per_resource_att_counter: dict[str, int] = {}
            for (entry, _), res in zip(all_tasks, results, strict=True):
                entry["fetches"].append(res)
                st = str(res["status"])
                status_counts[st] = status_counts.get(st, 0) + 1
                discovered = _filter_discovered_pdfs(
                    entry["id"],
                    list(res.get("discovered_pdf_links") or []),
                )
                existing_urls = {f["url"] for f in entry["fetches"]}
                for pdf_url in discovered:
                    if pdf_url in existing_urls:
                        continue
                    existing_urls.add(pdf_url)
                    next_num = per_resource_att_counter.get(entry["id"], 0) + 1
                    per_resource_att_counter[entry["id"]] = next_num
                    ftask = asyncio.create_task(
                        _fetch_single_url(
                            client,
                            sem,
                            res_id=entry["id"],
                            idx=f"att{next_num}",
                            url=pdf_url,
                            files_dir=files_dir,
                            extracted_dir=extracted_dir,
                        )
                    )
                    followup_tasks.append((entry, ftask))

            if followup_tasks:
                followup_results = await asyncio.gather(*(t for _, t in followup_tasks))
                for (entry, _), fres in zip(followup_tasks, followup_results, strict=True):
                    entry["fetches"].append(fres)
                    fst = str(fres["status"])
                    status_counts[fst] = status_counts.get(fst, 0) + 1

    manifest = {
        "generated_at": datetime.now(UTC).isoformat(),
        "total_resources": len(resources_out),
        "status_counts": dict(sorted(status_counts.items())),
        "resources": resources_out,
    }
    manifest_path = data_dir / "guidelines_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="Fetch & audit open GBV guidelines & laws.")
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=Path(__file__).resolve().parent.parent / "data",
    )
    parser.add_argument("--include-tier-iii", action="store_true")
    args = parser.parse_args()

    manifest = asyncio.run(
        run_fetch(data_dir=args.data_dir, include_tier_iii=args.include_tier_iii)
    )
    print(f"Total catalog entries: {manifest['total_resources']}")
    print("Status summary:", json.dumps(manifest["status_counts"], indent=2))


if __name__ == "__main__":
    main()
