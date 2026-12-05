"""Advisory-only automated content analysis rules (FR-054, FR-055)."""

import re

_PHONE_RE = re.compile(r"(?:\+251|0)[79]\d{8}")
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_CRISIS_TERMS = ("suicide", "kill myself", "end my life", "self-harm")
_HARASSMENT_TERMS = ("kill you", "i will find you", "slut", "whore")


def analyze_text_for_advisory_flags(text: str) -> list[tuple[str, str]]:
    """Return list of (risk_level, reason) advisory flags. Never triggers auto-removal."""
    findings: list[tuple[str, str]] = []
    lowered = text.lower()

    if _PHONE_RE.search(text) or _EMAIL_RE.search(text):
        findings.append(("medium", "Possible personal contact/PII exposure detected."))

    if any(term in lowered for term in _CRISIS_TERMS):
        findings.append(("high", "Possible self-harm or acute crisis language detected."))

    if any(term in lowered for term in _HARASSMENT_TERMS):
        findings.append(("high", "Possible severe harassment or threat detected."))

    return findings
