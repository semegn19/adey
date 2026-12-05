"""Comprehensive i18n / localization completeness tests across all 5 supported languages."""

import ast
import json
import uuid
from datetime import UTC, datetime
from pathlib import Path

import pytest
from httpx import AsyncClient

from app.core.i18n import SUPPORTED_LANGS, pick_language, resolve_i18n
from app.modules.auth.service import get_password_reset_accepted_message, get_safety_pledge_notice
from app.modules.consent.catalogue import CONSENT_CATALOGUE
from app.modules.rag.brain import _build_deterministic_fallback, _merge_actions
from app.modules.rag.memory import DirectoryHit
from app.modules.rag.models import RagChunk
from app.modules.rag.safety import detect_crisis, get_disclaimer, scrub_reply
from app.modules.safety.models import SafetyEvent
from app.modules.safety.nearby_service import (
    NEARBY_ELIGIBILITY_NOTICE_I18N,
    NEARBY_EXPECTATION_NOTICE_I18N,
    NEARBY_PLATFORM_LIMITATION_I18N,
)
from app.modules.safety.service import _to_response

BACKEND_ROOT = Path(__file__).resolve().parent.parent
NON_EN_LANGS = ("am", "om", "ti", "so")


def test_curated_guideline_jsons_have_all_five_languages() -> None:
    curated_dir = BACKEND_ROOT / "data" / "curated"
    json_files = sorted(curated_dir.glob("*.json"))
    assert json_files, "Expected curated JSON files in backend/data/curated/"

    for json_path in json_files:
        items = json.loads(json_path.read_text(encoding="utf-8"))
        for item in items:
            ref = item.get("external_ref", "<unknown>")
            for field in ("title_i18n", "summary_i18n", "body_i18n"):
                mapping = item.get(field) or {}
                for lang in SUPPORTED_LANGS:
                    text = (mapping.get(lang) or "").strip()
                    assert text, f"{json_path.name} {ref} missing {field}[{lang!r}]"


def test_seed_py_i18n_dicts_cover_all_five_languages() -> None:
    seed_path = BACKEND_ROOT / "app" / "seed.py"
    tree = ast.parse(seed_path.read_text(encoding="utf-8"))
    missing: list[str] = []
    expected = set(SUPPORTED_LANGS)

    for node in ast.walk(tree):
        if (
            isinstance(node, ast.keyword)
            and node.arg
            and node.arg.endswith("_i18n")
            and isinstance(node.value, ast.Dict)
        ):
            keys = {k.value for k in node.value.keys if isinstance(k, ast.Constant)}
            if expected - keys:
                missing.append(f"L{node.lineno}:{node.arg}={sorted(expected - keys)}")
        elif isinstance(node, ast.Dict):
            for k, v in zip(node.keys, node.values, strict=False):
                if (
                    isinstance(k, ast.Constant)
                    and isinstance(k.value, str)
                    and k.value.endswith("_i18n")
                    and isinstance(v, ast.Dict)
                ):
                    keys = {kk.value for kk in v.keys if isinstance(kk, ast.Constant)}
                    if expected - keys:
                        missing.append(f"L{v.lineno}:{k.value}={sorted(expected - keys)}")
        elif isinstance(node, ast.keyword) and node.arg == "summary_i18n":
            pass

    # Exempt the single intentional demo summary_i18n fallback fixture (line ~410 in seed.py)
    filtered = [
        m for m in missing
        if not (m.endswith("summary_i18n=['am']") and int(m.split(":")[0][1:]) < 430)
    ]
    assert not filtered, f"Incomplete *_i18n dicts in seed.py: {filtered}"


def test_core_i18n_warnings_and_language_negotiation_are_localized() -> None:
    assert pick_language(lang_param="om-ET", accept_language="en") == "om"
    assert pick_language(lang_param=None, accept_language="ti-ET,en;q=0.8") == "ti"
    assert pick_language(lang_param=None, accept_language=None, actor_lang="so") == "so"

    fb_notices = {
        lang: resolve_i18n(
            {"en": "English source only"},
            requested_lang=lang,
            review_status={"en": "human_reviewed"},
        ).review_warning
        for lang in NON_EN_LANGS
    }
    for lang, notice in fb_notices.items():
        assert notice and "unavailable" not in notice, (
            f"Fallback warning stayed English for {lang}"
        )

    rev_warnings = {
        lang: resolve_i18n(
            {"en": "Title", lang: "Localized Title"},
            requested_lang=lang,
            review_status={"en": "human_reviewed", lang: "draft"},
            safety_sensitive=True,
        ).review_warning
        for lang in NON_EN_LANGS
    }
    for lang, warning in rev_warnings.items():
        assert warning and "human review" not in warning, (
            f"Unreviewed warning stayed English for {lang}"
        )


async def test_consent_catalogue_and_endpoint_localize_all_five_languages(
    client: AsyncClient,
) -> None:
    assert len(CONSENT_CATALOGUE) >= 10
    for purpose, spec in CONSENT_CATALOGUE.items():
        en_title = spec.localized_title("en")
        en_desc = spec.localized_description("en")
        en_ret = spec.localized_retention("en")
        for lang in NON_EN_LANGS:
            assert spec.localized_title(lang) != en_title, (
                f"{purpose} title stayed English for {lang}"
            )
            assert spec.localized_description(lang) != en_desc
            assert spec.localized_retention(lang) != en_ret

    resp = await client.get("/api/v1/consents/catalogue", params={"lang": "om"})
    assert resp.status_code == 200
    items = resp.json()
    assert len(items) == len(CONSENT_CATALOGUE)
    first_purpose = items[0]["purpose"]
    assert items[0]["title"] == CONSENT_CATALOGUE[first_purpose].localized_title("om")
    assert items[0]["title"] != CONSENT_CATALOGUE[first_purpose].localized_title("en")


@pytest.mark.parametrize("lang", NON_EN_LANGS)
async def test_voice_interpret_returns_localized_guidance(
    client: AsyncClient,
    lang: str,
) -> None:
    en_res = await client.post(
        "/api/v1/voice/interpret",
        json={
            "transcript": "open emergency sos",
            "language": "en",
            "mic_permission_confirmed": True,
        },
    )
    loc_res = await client.post(
        "/api/v1/voice/interpret",
        json={
            "transcript": "open emergency sos",
            "language": lang,
            "mic_permission_confirmed": True,
        },
    )
    assert en_res.status_code == 200 and loc_res.status_code == 200
    assert loc_res.json()["spoken_guidance"] != en_res.json()["spoken_guidance"]
    assert loc_res.json()["non_voice_fallback"] != en_res.json()["non_voice_fallback"]

    en_unknown = await client.post(
        "/api/v1/voice/interpret",
        json={
            "transcript": "blablabla random gibberish",
            "language": "en",
            "mic_permission_confirmed": True,
        },
    )
    loc_unknown = await client.post(
        "/api/v1/voice/interpret",
        json={
            "transcript": "blablabla random gibberish",
            "language": lang,
            "mic_permission_confirmed": True,
        },
    )
    assert loc_unknown.json()["intent"] == "unknown"
    assert loc_unknown.json()["spoken_guidance"] != en_unknown.json()["spoken_guidance"]


def test_rag_safety_and_fallback_localize_all_five_languages() -> None:
    en_alert, en_actions = detect_crisis("He is here beating me right now", "en")
    assert en_alert.level == "imminent_danger"
    en_action_labels = [a.label for a in en_actions]

    fake_chunk = RagChunk(
        chunk_id="C1",
        source_id="src-1",
        title="Guide One",
        corpus_tier="curated_guideline",
        lang="om",
        text="Test guidance body",
        translation_status="draft",
    )
    fake_hit = DirectoryHit(
        name="Center A",
        region="Oromia",
        city="Adama",
        category="one_stop_centre",
        phones=[],
        services_summary=None,
    )

    _, en_warnings = scrub_reply(
        "Call 6388 or 0911999888 with outdated zidovudine AZT+3TC",
        cited_chunks=[fake_chunk],
        all_context_chunks=[fake_chunk],
        lang="en",
    )

    for lang in NON_EN_LANGS:
        alert, actions = detect_crisis("He is here beating me right now", lang)
        assert alert.banner != en_alert.banner
        assert [a.label for a in actions] != en_action_labels
        assert get_disclaimer(lang) != get_disclaimer("en")

        cleaned, warnings = scrub_reply(
            "Call 6388 or 0911999888 with outdated zidovudine AZT+3TC",
            cited_chunks=[fake_chunk],
            all_context_chunks=[fake_chunk],
            lang=lang,
        )
        assert "[verify phone" not in cleaned
        assert warnings != en_warnings

        fallback = _build_deterministic_fallback(
            lang=lang,
            crisis_banner=None,
            chunks=[fake_chunk],
            directory_hits=[fake_hit],
        )
        assert "From verified source" not in fallback
        assert "Verified support options" not in fallback

        merged = _merge_actions([], [fake_hit], lang=lang)
        assert merged[0].label != "View Verified Support Centers"


def test_safety_and_auth_notices_localize_all_five_languages() -> None:
    event = SafetyEvent(
        id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        event_type="sos",
        trigger_method="button",
        status="delivered",
        created_at=datetime.now(UTC),
    )
    en_resp = _to_response(event, [], lang="en")
    assert "No live police" in en_resp.honest_status_notice

    for lang in NON_EN_LANGS:
        loc_resp = _to_response(event, [], lang=lang)
        assert loc_resp.honest_status_notice != en_resp.honest_status_notice
        assert loc_resp.platform_limitation_notice != en_resp.platform_limitation_notice
        assert NEARBY_ELIGIBILITY_NOTICE_I18N[lang] != NEARBY_ELIGIBILITY_NOTICE_I18N["en"]
        assert NEARBY_EXPECTATION_NOTICE_I18N[lang] != NEARBY_EXPECTATION_NOTICE_I18N["en"]
        assert NEARBY_PLATFORM_LIMITATION_I18N[lang] != NEARBY_PLATFORM_LIMITATION_I18N["en"]
        assert get_safety_pledge_notice(lang) != get_safety_pledge_notice("en")
        assert (
            get_password_reset_accepted_message(lang)
            != get_password_reset_accepted_message("en")
        )
