"""Pydantic request and response schemas for the F-02 RAG Support Assistant."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.modules.auth.schemas import SupportedLang


class RagCitation(BaseModel):
    """Structured source reference returned with factual guidance (FR-041)."""

    chunk_id: str
    source_id: str
    title: str
    corpus_tier: str
    lang: str
    page_hint: str | None = None
    source_url: str | None = None
    t4_caution: str | None = None
    translation_status: str | None = None


class RagRecommendedAction(BaseModel):
    """Actionable support shortcut for crisis, directory, or SOS routing (FR-044, FR-045)."""

    action_type: Literal["sos", "helpline", "directory", "resource", "self_care"]
    label: str
    target: str
    phone: str | None = None
    description: str | None = None


class RagCrisisAlert(BaseModel):
    """Deterministic crisis detection metadata surfaced alongside the reply (FR-045)."""

    level: Literal["none", "post_rape_window", "urgent_medical", "imminent_danger", "self_harm"] = (
        "none"
    )
    banner: str | None = None
    helplines: list[RagRecommendedAction] = Field(default_factory=list)


class RagChatRequest(BaseModel):
    """User or guest question submitted to the RAG support assistant."""

    message: str = Field(..., min_length=1, max_length=2000)
    conversation_id: uuid.UUID | None = None
    lang: SupportedLang | None = None
    region: str | None = Field(default=None, max_length=100)
    save_history: bool = True
    retrieval_only: bool = False
    include_audio: bool = False
    include_intro: bool = True


class RagChatResponse(BaseModel):
    """Grounded assistant response with citations, disclaimers, and safety routing."""

    conversation_id: uuid.UUID | None = None
    reply: str
    lang: SupportedLang
    citations: list[RagCitation] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    crisis_alert: RagCrisisAlert = Field(default_factory=RagCrisisAlert)
    recommended_actions: list[RagRecommendedAction] = Field(default_factory=list)
    uncertainty_flag: bool = False
    disclaimer: str
    history_saved: bool = False
    audio_base64: str | None = None
    audio_mime: str | None = None
    audio_tts_available: bool = False


class RagTtsRequest(BaseModel):
    """Stateless text-to-speech synthesis request (zero text logging)."""

    text: str = Field(..., min_length=1, max_length=4000)
    lang: SupportedLang = "en"


class RagTtsResponse(BaseModel):
    """In-memory synthesized audio payload for Listen playback."""

    audio_base64: str | None = None
    audio_mime: str | None = None
    audio_tts_available: bool = False
    audio_retained: bool = False


class RagVoiceResponse(RagChatResponse):
    """Voice-first RAG response with transcript and optional in-memory TTS audio."""

    transcript: str = ""
    transcription_ok: bool = True
    audio_retained: bool = False


class RagConversationSummary(BaseModel):
    """Encrypted-title conversation metadata for listing history."""

    id: uuid.UUID
    title: str
    lang: str
    turn_count: int
    expires_at: datetime
    created_at: datetime
    updated_at: datetime


class RagMessageItem(BaseModel):
    """Decrypted single conversation message."""

    id: uuid.UUID
    role: Literal["user", "assistant"]
    content: str
    citations: list[RagCitation] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    uncertainty_flag: bool = False
    created_at: datetime


class RagConversationDetail(BaseModel):
    """Full decrypted conversation thread for its owner."""

    id: uuid.UUID
    title: str
    lang: str
    turn_count: int
    expires_at: datetime
    messages: list[RagMessageItem] = Field(default_factory=list)


class RagIngestResponse(BaseModel):
    """Result summary from corpus ingestion and embedding backfill."""

    upserted_chunks: int
    unchanged_chunks: int
    deactivated_chunks: int
    embedded_chunks: int
    total_active_chunks: int
