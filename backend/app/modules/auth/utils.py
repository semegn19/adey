"""Phone normalization and pseudonym generation helpers."""

import re
import secrets

_PHONE_CLEAN_RE = re.compile(r"[\s\-()]+")
_E164_RE = re.compile(r"^\+[1-9]\d{7,14}$")

_PSEUDONYM_WORDS = (
    "acacia",
    "amber",
    "cedar",
    "cloud",
    "clover",
    "dawn",
    "dove",
    "fern",
    "hazel",
    "iris",
    "lark",
    "lily",
    "lotus",
    "maple",
    "olive",
    "river",
    "sage",
    "starling",
    "willow",
    "wren",
)


def normalize_phone(raw_phone: str) -> str:
    """Normalize Ethiopian local numbers (09/07...) and E.164 numbers consistently."""
    cleaned = _PHONE_CLEAN_RE.sub("", raw_phone.strip())
    if cleaned.startswith("00"):
        cleaned = "+" + cleaned[2:]
    elif cleaned.startswith("0") and len(cleaned) == 10 and cleaned[1] in ("7", "9"):
        cleaned = "+251" + cleaned[1:]
    elif cleaned.startswith("251") and len(cleaned) == 12:
        cleaned = "+" + cleaned

    if not _E164_RE.match(cleaned):
        raise ValueError(
            "Phone number must be valid E.164 (e.g. +251911223344) or Ethiopian 09/07 format."
        )
    return cleaned


def generate_pseudonym_handle() -> str:
    """Generate a non-identifying random pseudonym handle."""
    word = secrets.choice(_PSEUDONYM_WORDS)
    suffix = secrets.token_hex(2)
    return f"{word}_{suffix}"
