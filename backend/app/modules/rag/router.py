"""API endpoints for the F-02 RAG Support & Guidance Assistant (FR-040 to FR-045)."""

import base64
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Header, Query, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import (
    ActorContext,
    get_current_actor,
    get_optional_actor,
    require_roles,
)
from app.core.exceptions import ForbiddenError
from app.core.i18n import SUPPORTED_LANGS
from app.core.uploads import MAX_AUDIO_UPLOAD_BYTES, read_bounded_upload
from app.modules.auth.schemas import SupportedLang
from app.modules.rag.brain import answer_rag_query
from app.modules.rag.history import (
    delete_all_conversations,
    delete_conversation,
    get_conversation_detail,
    list_conversations,
)
from app.modules.rag.ingestor import ingest_rag_corpus
from app.modules.rag.safety import get_disclaimer
from app.modules.rag.schemas import (
    RagChatRequest,
    RagChatResponse,
    RagConversationDetail,
    RagConversationSummary,
    RagCrisisAlert,
    RagIngestResponse,
    RagRecommendedAction,
    RagTtsRequest,
    RagTtsResponse,
    RagVoiceResponse,
)
from app.modules.rag.voice_io import synthesize_speech_in_memory, transcribe_audio_in_memory

rag_router = APIRouter(prefix="/rag", tags=["rag-assistant"])
admin_rag_router = APIRouter(prefix="/admin/rag", tags=["admin-rag"])


@rag_router.post("/chat", response_model=RagChatResponse)
async def chat_with_assistant(
    payload: RagChatRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    actor: Annotated[ActorContext | None, Depends(get_optional_actor)],
    accept_language: Annotated[str | None, Header()] = None,
) -> RagChatResponse:
    """Answer survivor-support questions grounded in the audited knowledge base (FR-040..045)."""
    return await answer_rag_query(
        db,
        payload=payload,
        actor=actor,
        accept_language=accept_language,
    )


_VOICE_RETRY_MESSAGES: dict[str, str] = {
    "en": (
        "I could not hear that clearly. Please try speaking again in a quiet place, or type your "
        "question. If you need immediate help, call 7711 (EWLA), 991, or 907."
    ),
    "am": (
        "ድምፅዎን በግልጽ መስማት አልቻልኩም። እባክዎ ጸጥ ባለ ቦታ እንደገና ይናገሩ ወይም ጥያቄዎን ይጻፉ። "
        "አስቸኳይ እርዳታ ከፈለጉ 7711 (EWLA)፣ 991 ወይም 907 ይደውሉ።"
    ),
    "om": (
        "Sagalee keessan sirriitti dhaga'uu hin dandeenye. Bakka tasgabbaa'aa ta'etti irra deebi'aa "
        "dubbadhaa ykn gaaffii keessan barreessaa. Gargaarsa hatattamaaf 7711, 991 ykn 907 bilbilaa."
    ),
    "ti": (
        "ድምፅኹም ብንፁር ክሰምዖ ኣይከኣልኩን። በጃኹም ኣብ ህዱእ ቦታ እንደገና ተዛረቡ ወይ ሕቶኹም ፅሐፉ። "
        "ህፁፅ ሓገዝ እንተደሊኹም 7711 (EWLA)፣ 991 ወይ 907 ደውሉ።"
    ),
    "so": (
        "Si cad uma maqlin codkaaga. Fadlan isku day inaad mar kale ku hadasho meel deggan, ama "
        "qor su'aashaada. Haddii aad u baahan tahay caawimaad degdeg ah, wac 7711, 991, ama 907."
    ),
}

_VOICE_RETRY_ACTIONS: list[RagRecommendedAction] = [
    RagRecommendedAction(
        action_type="helpline",
        label="EWLA National Toll-Free SGBV Hotline",
        target="tel:7711",
        phone="7711",
    ),
    RagRecommendedAction(
        action_type="helpline",
        label="Emergency Services",
        target="tel:991",
        phone="991",
    ),
    RagRecommendedAction(
        action_type="helpline",
        label="Ethiopian Red Cross Emergency Ambulance",
        target="tel:907",
        phone="907",
    ),
]


@rag_router.post("/voice", response_model=RagVoiceResponse)
async def voice_chat_with_assistant(
    db: Annotated[AsyncSession, Depends(get_db)],
    actor: Annotated[ActorContext | None, Depends(get_optional_actor)],
    audio: UploadFile = File(...),
    conversation_id: Annotated[uuid.UUID | None, Form()] = None,
    lang: Annotated[SupportedLang | None, Form()] = None,
    region: Annotated[str | None, Form(max_length=100)] = None,
    save_history: Annotated[bool, Form()] = True,
    mic_permission_confirmed: Annotated[bool, Form()] = False,
    include_audio: Annotated[bool, Form()] = True,
    retrieval_only: Annotated[bool, Form()] = False,
    accept_language: Annotated[str | None, Header()] = None,
) -> RagVoiceResponse:
    """In-memory voice-first RAG chat (STT -> answer_rag_query -> optional TTS)."""
    if not mic_permission_confirmed:
        raise ForbiddenError(
            "Microphone permission confirmation is required before processing voice input.",
            code="mic_permission_required",
        )

    audio_bytes = await read_bounded_upload(audio, max_bytes=MAX_AUDIO_UPLOAD_BYTES)
    stt = await transcribe_audio_in_memory(
        audio_bytes,
        audio.content_type,
        lang_hint=lang,
    )

    if not stt["transcript"] or stt["confidence"] == "low":
        eff_lang: SupportedLang = (
            lang if lang in SUPPORTED_LANGS else stt["detected_lang"]  # type: ignore[assignment]
        )
        if eff_lang not in SUPPORTED_LANGS:
            eff_lang = "en"
        retry_msg = _VOICE_RETRY_MESSAGES.get(eff_lang, _VOICE_RETRY_MESSAGES["en"])
        tts_bytes: bytes | None = None
        tts_mime: str | None = None
        if include_audio:
            tts_bytes, tts_mime = await synthesize_speech_in_memory(retry_msg, eff_lang)
        return RagVoiceResponse(
            conversation_id=conversation_id,
            reply=retry_msg,
            lang=eff_lang,
            citations=[],
            warnings=[],
            crisis_alert=RagCrisisAlert(level="none"),
            recommended_actions=list(_VOICE_RETRY_ACTIONS),
            uncertainty_flag=True,
            disclaimer=get_disclaimer(eff_lang),
            history_saved=False,
            transcript="",
            transcription_ok=False,
            audio_base64=base64.b64encode(tts_bytes).decode("ascii") if tts_bytes else None,
            audio_mime=tts_mime,
            audio_tts_available=tts_bytes is not None,
            audio_retained=False,
        )

    req_lang: SupportedLang | None = lang or stt["detected_lang"]  # type: ignore[assignment]
    rag_res = await answer_rag_query(
        db,
        payload=RagChatRequest(
            message=stt["transcript"],
            conversation_id=conversation_id,
            lang=req_lang,
            region=region,
            save_history=save_history,
            retrieval_only=retrieval_only,
        ),
        actor=actor,
        accept_language=accept_language,
    )

    tts_bytes = None
    tts_mime = None
    if include_audio:
        tts_bytes, tts_mime = await synthesize_speech_in_memory(rag_res.reply, rag_res.lang)

    return RagVoiceResponse(
        **rag_res.model_dump(exclude={"audio_base64", "audio_mime", "audio_tts_available"}),
        transcript=stt["transcript"],
        transcription_ok=True,
        audio_base64=base64.b64encode(tts_bytes).decode("ascii") if tts_bytes else None,
        audio_mime=tts_mime,
        audio_tts_available=tts_bytes is not None,
        audio_retained=False,
    )


@rag_router.post("/tts", response_model=RagTtsResponse)
async def synthesize_rag_tts(
    payload: RagTtsRequest,
    _: Annotated[ActorContext | None, Depends(get_optional_actor)],
) -> RagTtsResponse:
    """Statelessly synthesize MP3/WAV audio in RAM for typed chat Listen playback."""
    tts_bytes, tts_mime = await synthesize_speech_in_memory(payload.text, payload.lang)
    return RagTtsResponse(
        audio_base64=base64.b64encode(tts_bytes).decode("ascii") if tts_bytes else None,
        audio_mime=tts_mime,
        audio_tts_available=tts_bytes is not None,
        audio_retained=False,
    )


@rag_router.get("/conversations", response_model=list[RagConversationSummary])
async def get_my_conversations(
    actor: Annotated[ActorContext, Depends(get_current_actor)],
    db: Annotated[AsyncSession, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
) -> list[RagConversationSummary]:
    """List saved encrypted RAG conversations for the authenticated user or guest."""
    return await list_conversations(db, actor=actor, limit=limit)


@rag_router.get("/conversations/{conversation_id}", response_model=RagConversationDetail)
async def get_my_conversation_detail(
    conversation_id: uuid.UUID,
    actor: Annotated[ActorContext, Depends(get_current_actor)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> RagConversationDetail:
    """Retrieve and decrypt a single conversation owned by the current actor."""
    return await get_conversation_detail(db, actor=actor, conversation_id=conversation_id)


@rag_router.delete(
    "/conversations/{conversation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def clear_single_conversation(
    conversation_id: uuid.UUID,
    actor: Annotated[ActorContext, Depends(get_current_actor)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> None:
    """Immediately hard-delete one conversation (survivor device safety)."""
    await delete_conversation(db, actor=actor, conversation_id=conversation_id)


@rag_router.delete("/conversations", status_code=status.HTTP_200_OK)
async def clear_all_conversations(
    actor: Annotated[ActorContext, Depends(get_current_actor)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict[str, int]:
    """Immediately hard-delete all saved RAG conversations for the current actor."""
    deleted = await delete_all_conversations(db, actor=actor)
    return {"deleted_conversations": deleted}


@admin_rag_router.post("/ingest", response_model=RagIngestResponse)
async def trigger_rag_corpus_ingest(
    _: Annotated[ActorContext, Depends(require_roles("admin", "human_verifier"))],
    db: Annotated[AsyncSession, Depends(get_db)],
    compute_embeddings: Annotated[bool, Query()] = True,
) -> RagIngestResponse:
    """Synchronize audited corpus_chunks.jsonl into PGVector and backfill embeddings."""
    return await ingest_rag_corpus(db, compute_embeddings=compute_embeddings)
