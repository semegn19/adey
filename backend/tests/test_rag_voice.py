"""Unit tests for the voice-first RAG audio I/O pipeline (POST /api/v1/rag/voice)."""

import base64
from unittest.mock import AsyncMock, patch

from httpx import AsyncClient

from app.modules.rag.memory import RetrievalResult
from app.modules.rag.models import RagChunk
from app.modules.rag.voice_io import clean_text_for_speech, normalize_audio_mime


def test_mime_normalization_and_speech_cleaning() -> None:
    assert normalize_audio_mime("audio/webm;codecs=opus") == "audio/webm"
    assert normalize_audio_mime("AUDIO/OGG; codecs=opus") == "audio/ogg"
    cleaned = clean_text_for_speech(
        "**Call 7711** [SRC:GUIDE-01::en] or see https://example.org/help for #info."
    )
    assert cleaned == "Call 7711 or see for info."


async def test_voice_requires_mic_permission_403(client: AsyncClient) -> None:
    resp = await client.post(
        "/api/v1/rag/voice",
        data={"mic_permission_confirmed": "false"},
        files={"audio": ("voice.webm", b"fake-audio-bytes", "audio/webm;codecs=opus")},
    )
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "mic_permission_required"


async def test_voice_spoken_crisis_skips_llm_and_returns_tts(client: AsyncClient) -> None:
    fake_mp3 = b"ID3-FAKE-MP3-BYTES"
    llm_mock = AsyncMock(side_effect=AssertionError("llm_chat must not be called on crisis"))

    cases = [
        ("He is here beating me right now", "en", "imminent_danger"),
        ("ተደፈርኩ አሁን ምን ላድርግ?", "am", "post_rape_window"),
    ]
    for transcript, lang, expected_level in cases:
        with (
            patch(
                "app.modules.rag.router.transcribe_audio_in_memory",
                new=AsyncMock(
                    return_value={
                        "transcript": transcript,
                        "detected_lang": lang,
                        "confidence": "high",
                    }
                ),
            ),
            patch("app.modules.rag.brain.llm_chat", new=llm_mock),
            patch("app.modules.rag.brain.search_live_directory", new=AsyncMock(return_value=[])),
            patch(
                "app.modules.rag.router.synthesize_speech_in_memory",
                new=AsyncMock(return_value=(fake_mp3, "audio/mpeg")),
            ),
        ):
            resp = await client.post(
                "/api/v1/rag/voice",
                data={"mic_permission_confirmed": "true", "save_history": "false"},
                files={"audio": ("crisis.ogg", b"ogg-bytes", "audio/ogg;codecs=opus")},
            )
        assert resp.status_code == 200
        data = resp.json()
        assert data["transcription_ok"] is True
        assert data["transcript"] == transcript
        assert data["crisis_alert"]["level"] == expected_level
        assert "7711" in data["reply"]
        assert data["audio_retained"] is False
        assert data["audio_tts_available"] is True
        assert data["audio_mime"] == "audio/mpeg"
        assert base64.b64decode(data["audio_base64"]) == fake_mp3

    assert llm_mock.await_count == 0


async def test_voice_spoken_economic_abuse_full_pipeline(client: AsyncClient) -> None:
    econ_chunk = RagChunk(
        chunk_id="GUIDE-ECON::en",
        source_id="GUIDE-ECON",
        title="Economic Abuse & Financial Rights",
        category="legal",
        secondary_categories=[],
        lang="en",
        corpus_tier="curated_playbook",
        authority_weight=1.35,
        jurisdiction="Ethiopia",
        publisher="BRUH-Enat",
        year="2026",
        currency="Current",
        source_url=None,
        page_hint=None,
        t4_caution=None,
        translation_status="human_reviewed",
        text="Controlling money and forbidding work is recognized as economic abuse.",
        content_sha256="econhash",
        is_active=True,
    )
    fake_mp3 = b"MP3-ECON-GUIDANCE"

    with (
        patch(
            "app.modules.rag.router.transcribe_audio_in_memory",
            new=AsyncMock(
                return_value={
                    "transcript": "My husband controls all the money and will not let me work.",
                    "detected_lang": "en",
                    "confidence": "high",
                }
            ),
        ),
        patch(
            "app.modules.rag.brain.hybrid_search",
            new=AsyncMock(
                return_value=RetrievalResult(
                    chunks=[econ_chunk], t4_overrides=[], directory_hits=[]
                )
            ),
        ),
        patch("app.modules.rag.brain.chat_json", new=AsyncMock(return_value={"selected": [1]})),
        patch(
            "app.modules.rag.brain.llm_chat",
            new=AsyncMock(
                return_value=(
                    "Controlling your money and stopping you from working is recognized as "
                    "economic abuse [SRC:GUIDE-ECON::en]. It is not your fault."
                )
            ),
        ),
        patch(
            "app.modules.rag.router.synthesize_speech_in_memory",
            new=AsyncMock(return_value=(fake_mp3, "audio/mpeg")),
        ),
    ):
        resp = await client.post(
            "/api/v1/rag/voice",
            data={"mic_permission_confirmed": "true", "save_history": "false"},
            files={"audio": ("question.mp3", b"mp3-bytes", "audio/mpeg")},
        )
    assert resp.status_code == 200
    data = resp.json()
    assert data["transcription_ok"] is True
    assert "economic abuse" in data["reply"].lower()
    assert len(data["citations"]) == 1
    assert data["citations"][0]["chunk_id"] == "GUIDE-ECON::en"
    assert data["audio_tts_available"] is True
    assert base64.b64decode(data["audio_base64"]) == fake_mp3
    assert data["audio_retained"] is False


async def test_voice_tts_fallback_for_om_ti_or_tts_error(client: AsyncClient) -> None:
    with (
        patch(
            "app.modules.rag.router.transcribe_audio_in_memory",
            new=AsyncMock(
                return_value={
                    "transcript": "Akkam, gargaarsa seeraa eessan argadha?",
                    "detected_lang": "om",
                    "confidence": "high",
                }
            ),
        ),
        patch(
            "app.modules.rag.brain.hybrid_search",
            new=AsyncMock(return_value=RetrievalResult(chunks=[], t4_overrides=[], directory_hits=[])),
        ),
        patch("app.modules.rag.brain.chat_json", new=AsyncMock(return_value={"selected": []})),
    ):
        resp = await client.post(
            "/api/v1/rag/voice",
            data={"mic_permission_confirmed": "true", "save_history": "false", "lang": "om"},
            files={"audio": ("oromo.wav", b"wav-bytes", "audio/wav")},
        )
    assert resp.status_code == 200
    data = resp.json()
    assert data["transcription_ok"] is True
    assert data["lang"] == "om"
    assert data["audio_base64"] is None
    assert data["audio_tts_available"] is False
    assert "7711" in data["reply"]


async def test_voice_unintelligible_audio_returns_safe_retry_no_guess(client: AsyncClient) -> None:
    with (
        patch(
            "app.modules.rag.router.transcribe_audio_in_memory",
            new=AsyncMock(
                return_value={"transcript": "", "detected_lang": "en", "confidence": "low"}
            ),
        ),
        patch(
            "app.modules.rag.router.synthesize_speech_in_memory",
            new=AsyncMock(return_value=(None, None)),
        ),
    ):
        resp = await client.post(
            "/api/v1/rag/voice",
            data={"mic_permission_confirmed": "true", "save_history": "false"},
            files={"audio": ("silent.webm", b"0000", "audio/webm")},
        )
    assert resp.status_code == 200
    data = resp.json()
    assert data["transcription_ok"] is False
    assert data["transcript"] == ""
    assert data["uncertainty_flag"] is True
    assert any(a["phone"] == "7711" for a in data["recommended_actions"])
    assert any(a["phone"] == "991" for a in data["recommended_actions"])
    assert data["audio_retained"] is False


async def test_gemini_tts_fallback_for_om_and_ti_pcm_to_wav() -> None:
    import httpx

    from app.core.config import Settings
    from app.modules.rag.voice_io import synthesize_speech_in_memory

    pcm_samples = b"\x00\x01" * 100
    pcm_b64 = base64.b64encode(pcm_samples).decode("ascii")

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "inlineData": {
                                        "mimeType": "audio/L16;codec=pcm;rate=24000",
                                        "data": pcm_b64,
                                    }
                                }
                            ]
                        }
                    }
                ]
            },
        )

    cfg = Settings(GEMINI_API_KEY="test-key", GEMINI_TTS_MODEL="gemini-2.5-flash-preview-tts")
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
        wav_bytes, mime = await synthesize_speech_in_memory(
            "Gargaarsa seeraa argachuuf 7711 bilbilaa.",
            "om",
            settings=cfg,
            http_client=http_client,
        )
    assert mime == "audio/wav"
    assert wav_bytes is not None and wav_bytes.startswith(b"RIFF")

    # Missing key -> graceful (None, None)
    no_key_cfg = Settings(GEMINI_API_KEY="")
    none_bytes, none_mime = await synthesize_speech_in_memory("Selam", "ti", settings=no_key_cfg)
    assert (none_bytes, none_mime) == (None, None)


async def test_rag_tts_endpoint_and_chat_include_audio(client: AsyncClient) -> None:
    fake_mp3 = b"ID3-TYPED-MP3"
    with patch(
        "app.modules.rag.router.synthesize_speech_in_memory",
        new=AsyncMock(return_value=(fake_mp3, "audio/mpeg")),
    ):
        tts_resp = await client.post(
            "/api/v1/rag/tts",
            json={"text": "Call 7711 for free legal aid.", "lang": "en"},
        )
    assert tts_resp.status_code == 200
    tts_data = tts_resp.json()
    assert tts_data["audio_tts_available"] is True
    assert tts_data["audio_mime"] == "audio/mpeg"
    assert tts_data["audio_retained"] is False
    assert base64.b64decode(tts_data["audio_base64"]) == fake_mp3

    with (
        patch(
            "app.modules.rag.brain.synthesize_speech_in_memory",
            new=AsyncMock(return_value=(fake_mp3, "audio/mpeg")),
        ),
        patch("app.modules.rag.brain.search_live_directory", new=AsyncMock(return_value=[])),
    ):
        chat_resp = await client.post(
            "/api/v1/rag/chat",
            json={
                "message": "He is hitting me right now",
                "include_audio": True,
                "save_history": False,
            },
        )
    assert chat_resp.status_code == 200
    chat_data = chat_resp.json()
    assert chat_data["audio_tts_available"] is True
    assert chat_data["audio_mime"] == "audio/mpeg"
    assert base64.b64decode(chat_data["audio_base64"]) == fake_mp3
