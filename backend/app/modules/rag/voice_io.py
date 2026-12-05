"""Shared in-memory voice STT (Gemini multimodal) and TTS (edge-tts + Gemini TTS) service."""

import asyncio
import base64
from functools import lru_cache
import io
import logging
from pathlib import Path
import re
import wave

import edge_tts
import httpx

from app.core.config import Settings, get_settings
from app.core.exceptions import AppError
from app.core.i18n import SUPPORTED_LANGS
from app.modules.rag.llm import LLMUnavailableError, extract_json
from app.modules.rag.llm import chat as llm_chat

logger = logging.getLogger(__name__)

MAX_VOICE_AUDIO_BYTES = 10 * 1024 * 1024  # 10 MB

ALLOWED_AUDIO_MIMES: frozenset[str] = frozenset(
    {
        "audio/ogg",
        "audio/webm",
        "audio/mpeg",
        "audio/mp3",
        "audio/wav",
        "audio/mp4",
        "audio/aac",
    }
)

TTS_VOICES: dict[str, str] = {
    "am": "am-ET-MekdesNeural",
    "en": "en-KE-AsiliaNeural",
    "so": "so-SO-UbaxNeural",
}

_GEMINI_TTS_LANG_NAMES: dict[str, str] = {
    "om": "Afaan Oromoo",
    "ti": "Tigrinya",
    "am": "Amharic",
    "en": "English",
    "so": "Somali",
}

_SRC_RE = re.compile(r"\[\s*SRC\s*:[^\]]+\]", re.IGNORECASE)
_URL_RE = re.compile(r"https?://\S+", re.IGNORECASE)
_MD_RE = re.compile(r"[*_`#>]+")
_PCM_RATE_RE = re.compile(r"rate=(\d+)", re.IGNORECASE)


def normalize_audio_mime(mime_type: str | None) -> str:
    """Strip parameters (e.g. ;codecs=opus) and validate against allowed audio MIME types."""
    base = (mime_type or "").split(";", 1)[0].strip().lower()
    if base not in ALLOWED_AUDIO_MIMES:
        raise AppError(
            "Unsupported audio format. Allowed: ogg, webm, mpeg/mp3, wav, mp4, aac.",
            code="unsupported_audio_mime",
            status_code=415,
        )
    return base


def clean_text_for_speech(text: str) -> str:
    """Strip markdown, URLs, and citation tags so TTS output sounds natural."""
    cleaned = _SRC_RE.sub("", text or "")
    cleaned = _URL_RE.sub("", cleaned)
    cleaned = _MD_RE.sub("", cleaned)
    cleaned = re.sub(r"\(\s*\)", "", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def pcm16_to_wav_bytes(pcm_bytes: bytes, *, sample_rate: int = 24000) -> bytes:
    """Wrap raw 16-bit mono PCM audio bytes into a WAV container strictly in RAM."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)
    return buf.getvalue()


async def transcribe_audio_in_memory(
    audio_bytes: bytes,
    mime_type: str | None,
    lang_hint: str | None = None,
    *,
    settings: Settings | None = None,
    http_client: httpx.AsyncClient | None = None,
) -> dict[str, str]:
    """Transcribe audio strictly in RAM via Gemini inline_data without logging content."""
    if not audio_bytes or len(audio_bytes) > MAX_VOICE_AUDIO_BYTES:
        raise AppError(
            "Audio must be non-empty and at most 10 MB.",
            code="invalid_audio_size",
            status_code=400,
        )
    norm_mime = normalize_audio_mime(mime_type)
    fallback_lang = lang_hint if lang_hint in SUPPORTED_LANGS else "en"
    b64_audio = base64.b64encode(audio_bytes).decode("ascii")

    hint_note = (
        f" The user's preferred language hint is '{lang_hint}'."
        if lang_hint in SUPPORTED_LANGS
        else ""
    )
    messages = [
        {
            "role": "system",
            "content": (
                "You are a verbatim speech-to-text transcriber for Ethiopia (am, en, om, ti, so). "
                "Return STRICT JSON only: "
                '{"transcript": "...", "detected_lang": "am|en|om|ti|so", '
                '"confidence": "high|medium|low"}. '
                "Transcribe verbatim in the spoken language without translating or inventing words. "
                "If the audio is silent, noise-only, or unintelligible, return "
                '{"transcript": "", "detected_lang": "'
                + fallback_lang
                + '", "confidence": "low"}.'
            ),
        },
        {
            "role": "user",
            "content": f"Transcribe this audio verbatim.{hint_note}",
        },
    ]

    try:
        raw = await llm_chat(
            messages,
            max_tokens=600,
            temperature=0.0,
            priority="high",
            json_mode=True,
            extra_user_parts=[{"inline_data": {"mime_type": norm_mime, "data": b64_audio}}],
            settings=settings or get_settings(),
            http_client=http_client,
        )
    except LLMUnavailableError:
        logger.warning("Voice STT unavailable; returning low-confidence empty transcript.")
        return {"transcript": "", "detected_lang": fallback_lang, "confidence": "low"}

    parsed = extract_json(raw)
    if not isinstance(parsed, dict):
        return {"transcript": "", "detected_lang": fallback_lang, "confidence": "low"}

    transcript = str(parsed.get("transcript") or "").strip()
    detected_lang = str(parsed.get("detected_lang") or fallback_lang).strip().lower()
    if detected_lang not in SUPPORTED_LANGS:
        detected_lang = fallback_lang
    confidence = str(parsed.get("confidence") or "medium").strip().lower()
    if confidence not in ("high", "medium", "low"):
        confidence = "medium" if transcript else "low"
    if not transcript:
        confidence = "low"

    return {
        "transcript": transcript,
        "detected_lang": detected_lang,
        "confidence": confidence,
    }


@lru_cache(maxsize=1)
def _reference_adey_audio_b64() -> str | None:
    """Load backend/data/adey.aac into RAM once for wake-word reference matching."""
    ref_path = Path(__file__).resolve().parents[3] / "data" / "adey.aac"
    if not ref_path.is_file():
        return None
    try:
        return base64.b64encode(ref_path.read_bytes()).decode("ascii")
    except OSError:
        logger.warning("Could not read reference wake-word file at %s", ref_path)
        return None


async def match_wake_phrase_in_memory(
    audio_bytes: bytes,
    mime_type: str | None,
    target_phrase: str,
    lang_hint: str | None = None,
    *,
    settings: Settings | None = None,
    http_client: httpx.AsyncClient | None = None,
) -> dict[str, object]:
    """Match live microphone audio against a target phrase (and data/adey.aac when 'Adey') in RAM."""
    if not audio_bytes or len(audio_bytes) > MAX_VOICE_AUDIO_BYTES:
        raise AppError(
            "Audio must be non-empty and at most 10 MB.",
            code="invalid_audio_size",
            status_code=400,
        )
    norm_mime = normalize_audio_mime(mime_type)
    b64_audio = base64.b64encode(audio_bytes).decode("ascii")
    clean_phrase = (target_phrase or "Adey").strip()
    is_adey = clean_phrase.lower() in ("adey", "አደይ", "አዴይ")
    ref_b64 = _reference_adey_audio_b64() if is_adey else None

    if ref_b64:
        extra_parts = [
            {"inline_data": {"mime_type": "audio/aac", "data": ref_b64}},
            {"inline_data": {"mime_type": norm_mime, "data": b64_audio}},
        ]
        system_prompt = (
            "You are a wake-word detector for the Ethiopian safety app Adey. "
            "Audio clip 1 is the reference pronunciation of the activation word 'Adey' (አደይ). "
            "Audio clip 2 is live microphone audio. "
            "Determine whether the speaker in clip 2 says the activation word 'Adey' "
            "(matching the pronunciation in clip 1, even if an English listener might mishear it as 'a day' or 'aday'). "
            "Return STRICT JSON only: "
            '{"matched": true|false, "transcript": "...", "confidence": "high|medium|low"}. '
            "If clip 2 is silent or noise-only, return matched=false and empty transcript."
        )
        user_prompt = f"Check if audio clip 2 says '{clean_phrase}' (reference is audio clip 1)."
    else:
        extra_parts = [
            {"inline_data": {"mime_type": norm_mime, "data": b64_audio}},
        ]
        hint_note = f" Preferred language hint: '{lang_hint}'." if lang_hint in SUPPORTED_LANGS else ""
        system_prompt = (
            "You are a wake-word detector for Ethiopia (am, en, om, ti, so). "
            "Determine whether the microphone audio contains the target activation phrase. "
            "Return STRICT JSON only: "
            '{"matched": true|false, "transcript": "...", "confidence": "high|medium|low"}. '
            "If the audio is silent or noise-only, return matched=false and empty transcript."
        )
        user_prompt = f"Check if this audio contains the phrase '{clean_phrase}'.{hint_note}"

    try:
        raw = await llm_chat(
            [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            max_tokens=200,
            temperature=0.0,
            priority="high",
            json_mode=True,
            extra_user_parts=extra_parts,
            settings=settings or get_settings(),
            http_client=http_client,
        )
    except LLMUnavailableError:
        return {
            "matched": False,
            "transcript": "",
            "confidence": "low",
            "used_reference_audio": bool(ref_b64),
        }

    parsed = extract_json(raw)
    if not isinstance(parsed, dict):
        return {
            "matched": False,
            "transcript": "",
            "confidence": "low",
            "used_reference_audio": bool(ref_b64),
        }

    transcript = str(parsed.get("transcript") or "").strip()
    confidence = str(parsed.get("confidence") or "medium").strip().lower()
    if confidence not in ("high", "medium", "low"):
        confidence = "medium"
    matched = bool(parsed.get("matched"))
    return {
        "matched": matched,
        "transcript": transcript,
        "confidence": confidence,
        "used_reference_audio": bool(ref_b64),
    }


async def _synthesize_gemini_tts_in_memory(
    spoken_text: str,
    lang: str,
    *,
    timeout_seconds: float = 15.0,
    settings: Settings | None = None,
    http_client: httpx.AsyncClient | None = None,
) -> tuple[bytes | None, str | None]:
    """Synthesize speech in RAM via Gemini TTS (responseModalities=['AUDIO']) -> WAV."""
    cfg = settings or get_settings()
    if not cfg.GEMINI_API_KEY or not cfg.GEMINI_TTS_MODEL:
        return None, None

    lang_name = _GEMINI_TTS_LANG_NAMES.get(lang, lang)
    url = f"{cfg.GEMINI_BASE_URL.rstrip('/')}/models/{cfg.GEMINI_TTS_MODEL}:generateContent"
    payload = {
        "contents": [
            {
                "role": "user",
                "parts": [
                    {
                        "text": (
                            f"Read the following {lang_name} guidance aloud clearly, calmly, "
                            f"and naturally without adding extra words:\n\n{spoken_text[:2500]}"
                        )
                    }
                ],
            }
        ],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {
                "voiceConfig": {
                    "prebuiltVoiceConfig": {"voiceName": cfg.GEMINI_TTS_VOICE},
                }
            },
        },
    }

    owns_client = http_client is None
    client = http_client or httpx.AsyncClient(timeout=timeout_seconds)
    try:
        resp = await client.post(
            url,
            headers={"x-goog-api-key": cfg.GEMINI_API_KEY, "Content-Type": "application/json"},
            json=payload,
        )
        if resp.status_code >= 400:
            logger.warning("Gemini TTS HTTP %s for lang=%s; falling back to text.", resp.status_code, lang)
            return None, None
        data = resp.json()
    except Exception:
        logger.warning("Gemini TTS request failed for lang=%s; falling back to text.", lang)
        return None, None
    finally:
        if owns_client:
            await client.aclose()

    candidates = data.get("candidates") or []
    parts = ((candidates[0].get("content") or {}).get("parts") or []) if candidates else []
    for part in parts:
        inline = part.get("inlineData") or part.get("inline_data")
        if not isinstance(inline, dict) or not inline.get("data"):
            continue
        raw_bytes = base64.b64decode(inline["data"])
        mime = str(inline.get("mimeType") or inline.get("mime_type") or "audio/L16;rate=24000")
        if mime.lower().startswith("audio/wav"):
            return raw_bytes, "audio/wav"
        rate_match = _PCM_RATE_RE.search(mime)
        sample_rate = int(rate_match.group(1)) if rate_match else 24000
        return pcm16_to_wav_bytes(raw_bytes, sample_rate=sample_rate), "audio/wav"

    return None, None


async def synthesize_speech_in_memory(
    text: str,
    lang: str,
    *,
    timeout_seconds: float = 12.0,
    settings: Settings | None = None,
    http_client: httpx.AsyncClient | None = None,
) -> tuple[bytes | None, str | None]:
    """Synthesize calm audio in RAM: edge-tts (am/en/so) or Gemini TTS (om/ti), else (None, None)."""
    spoken_text = clean_text_for_speech(text)
    if not spoken_text:
        return None, None

    voice = TTS_VOICES.get(lang)
    if not voice:
        if lang in ("om", "ti"):
            return await _synthesize_gemini_tts_in_memory(
                spoken_text,
                lang,
                timeout_seconds=timeout_seconds,
                settings=settings,
                http_client=http_client,
            )
        return None, None

    async def _run_tts() -> bytes:
        communicate = edge_tts.Communicate(spoken_text[:2500], voice)
        buf = bytearray()
        async for chunk in communicate.stream():
            if chunk.get("type") == "audio" and chunk.get("data"):
                buf.extend(chunk["data"])
        return bytes(buf)

    try:
        audio_bytes = await asyncio.wait_for(_run_tts(), timeout=timeout_seconds)
    except Exception:
        logger.warning("edge-tts synthesis failed for lang=%s; falling back to text.", lang)
        return None, None

    if not audio_bytes:
        return None, None
    return audio_bytes, "audio/mpeg"
