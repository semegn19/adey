"""Multilingual resolution and translation-review warning helpers (F-25, FR-250 to FR-252)."""

from typing import Any

from pydantic import BaseModel

SUPPORTED_LANGS: tuple[str, ...] = ("en", "am", "om", "ti", "so")


class LocalizedField(BaseModel):
    """Resolved text with language fallback and translation review status (FR-251)."""

    text: str
    requested_lang: str
    resolved_lang: str
    is_fallback: bool
    translation_reviewed: bool
    review_warning: str | None = None


def pick_language(
    *,
    lang_param: str | None = None,
    accept_language: str | None = None,
    actor_lang: str | None = None,
) -> str:
    """Resolve language code in priority order: ?lang -> Accept-Language -> actor -> en."""
    candidates: list[str] = []
    if lang_param:
        candidates.append(lang_param.strip().lower().replace("_", "-").split("-")[0])
    if accept_language:
        for part in accept_language.split(","):
            code = part.split(";")[0].strip().lower().replace("_", "-").split("-")[0]
            if code:
                candidates.append(code)
    if actor_lang:
        candidates.append(actor_lang.strip().lower().replace("_", "-").split("-")[0])

    for cand in candidates:
        if cand in SUPPORTED_LANGS:
            return cand
    return "en"


def resolve_i18n(
    translations: dict[str, Any] | None,
    *,
    requested_lang: str,
    review_status: dict[str, Any] | None = None,
    safety_sensitive: bool = False,
) -> LocalizedField:
    """Pick the requested language or fall back to English/first available translation."""
    mapping = translations or {}
    reviews = review_status or {}

    if requested_lang in mapping and str(mapping[requested_lang]).strip():
        resolved_lang = requested_lang
    elif "en" in mapping and str(mapping["en"]).strip():
        resolved_lang = "en"
    elif mapping:
        resolved_lang = next(iter(mapping.keys()))
    else:
        return LocalizedField(
            text="",
            requested_lang=requested_lang,
            resolved_lang="en",
            is_fallback=requested_lang != "en",
            translation_reviewed=False,
            review_warning=None,
        )

    is_fallback = resolved_lang != requested_lang
    reviewed = reviews.get(resolved_lang) == "human_reviewed"

    warning: str | None = None
    if is_fallback:
        warning = _FALLBACK_WARNINGS.get(requested_lang, _FALLBACK_WARNINGS["en"]).format(
            requested_lang=requested_lang,
            resolved_lang=resolved_lang,
        )
    elif safety_sensitive and not reviewed:
        warning = _UNREVIEWED_WARNINGS.get(resolved_lang, _UNREVIEWED_WARNINGS["en"])

    return LocalizedField(
        text=str(mapping[resolved_lang]),
        requested_lang=requested_lang,
        resolved_lang=resolved_lang,
        is_fallback=is_fallback,
        translation_reviewed=reviewed,
        review_warning=warning,
    )


_FALLBACK_WARNINGS: dict[str, str] = {
    "en": "Requested language '{requested_lang}' is unavailable; showing '{resolved_lang}'.",
    "am": "የተጠየቀው ቋንቋ '{requested_lang}' አይገኝም፤ '{resolved_lang}' እየታየ ነው።",
    "om": "Afaan gaafatame '{requested_lang}' hin argamu; '{resolved_lang}' agarsiisaa jira.",
    "ti": "ዝተሓተተ ቋንቋ '{requested_lang}' ኣይርከብን፤ '{resolved_lang}' ይረአ ኣሎ።",
    "so": "Luqadda la codsaday '{requested_lang}' lama heli karo; waxaa muuqata '{resolved_lang}'.",
}

_UNREVIEWED_WARNINGS: dict[str, str] = {
    "en": (
        "This translation has not yet completed human review; verify critical legal or "
        "safety instructions with a trusted source."
    ),
    "am": (
        "ይህ ትርጉም ገና በሰው አልተገመገመም፤ ወሳኝ የሕግ ወይም የደህንነት መመሪያዎችን ከሚታመን ምንጭ ያረጋግጡ።"
    ),
    "om": (
        "Hiikkaan kun ammayyuu gamaaggama namaa hin xumurre; qajeelfama seeraa ykn "
        "nageenyaa murteessaa madda amanamaa irraa mirkaneessi."
    ),
    "ti": (
        "እዚ ትርጉም ገና ብሰብ ኣይተገምገመን፤ ወሳኒ ሕጋዊ ወይ ድሕነታዊ መምርሒታት ካብ እሙን ምንጪ ኣረጋግጺ።"
    ),
    "so": (
        "Tarjumaadani weli ma dhammayn dib-u-eegis bini'aadam; ka xaqiiji tilmaamaha "
        "muhiimka ah ee sharciga ama badbaadada ilo la aamini karo."
    ),
}
