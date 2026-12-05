"""Audit tests verifying the prepared F-02 RAG corpus safety and cleanliness rules."""

import json
from pathlib import Path

from scripts.prepare_rag_corpus import build_rag_corpus


def test_rag_corpus_build_safety_and_cleanliness() -> None:
    data_dir = Path(__file__).resolve().parent.parent / "data"
    stats = build_rag_corpus(data_dir=data_dir)
    assert stats["total_chunks"] > 500
    assert stats["by_tier"]["curated_override"] == 3
    assert stats["by_tier"]["curated_playbook"] == 60
    assert stats["by_tier"]["verified_directory"] == 8
    assert set(stats["by_lang"].keys()) == {"am", "en", "om", "so", "ti"}

    jsonl_path = data_dir / "rag" / "corpus_chunks.jsonl"
    chunks = [
        json.loads(line)
        for line in jsonl_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    source_ids = {c["source_id"] for c in chunks}
    # Excluded (iv) items must never appear
    assert "R29" not in source_ids
    assert "R35" not in source_ids
    assert "R46" not in source_ids

    # No raw PostScript glyph noise or unredacted 2016 ARV drug regimens
    for chunk in chunks:
        txt = chunk["text"]
        assert "/ETHIOPIC_SYLLABLE" not in txt
        if chunk["source_id"] == "R24":
            assert "Efavirenz" not in txt
            assert "TDF" not in txt
        if chunk["corpus_tier"] == "verified_directory":
            assert "safe house" not in chunk["title"].lower()
            assert "shelter" not in chunk["title"].lower()
