"""Encrypted, TTL-bounded survivor-safe conversation history & rolling compaction."""

import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.config import Settings, get_settings
from app.core.dependencies import ActorContext
from app.core.exceptions import NotFoundError
from app.core.security import FieldEncryptor
from app.modules.rag.llm import LLMUnavailableError
from app.modules.rag.llm import chat as llm_chat
from app.modules.rag.models import RagConversation, RagMessage
from app.modules.rag.schemas import (
    RagCitation,
    RagConversationDetail,
    RagConversationSummary,
    RagMessageItem,
)

logger = logging.getLogger(__name__)


def _get_encryptor() -> FieldEncryptor:
    return FieldEncryptor()


def _safe_decrypt(encryptor: FieldEncryptor, token: str | None) -> str:
    if not token:
        return ""
    try:
        return encryptor.decrypt_text(token)
    except ValueError:
        return "[encrypted content unavailable]"


async def lock_or_create_conversation(
    db: AsyncSession,
    *,
    actor: ActorContext,
    conversation_id: uuid.UUID | None,
    lang: str,
    first_message: str,
    settings: Settings | None = None,
) -> tuple[RagConversation, bool]:
    """Load and row-lock an existing conversation or create a new one (serialize.js pattern)."""
    cfg = settings or get_settings()
    now = datetime.now(UTC)
    expires_at = now + timedelta(days=cfg.RAG_HISTORY_RETENTION_DAYS)

    if conversation_id is not None:
        stmt = (
            select(RagConversation)
            .where(
                RagConversation.id == conversation_id,
                RagConversation.subject_type == actor.subject_type,
                RagConversation.subject_id == actor.subject_id,
            )
            .with_for_update()
        )
        conv = (await db.execute(stmt)).scalar_one_or_none()
        if conv is None:
            raise NotFoundError("Conversation not found.")
        conv.lang = lang
        conv.expires_at = expires_at
        return conv, False

    encryptor = _get_encryptor()
    title_preview = (first_message.strip().splitlines()[0] if first_message else "Support chat")[
        :80
    ]
    conv = RagConversation(
        subject_type=actor.subject_type,
        subject_id=actor.subject_id,
        lang=lang,
        title_encrypted=encryptor.encrypt_text(title_preview),
        turn_count=0,
        expires_at=expires_at,
    )
    db.add(conv)
    await db.flush()
    return conv, True


async def load_context_turns(
    db: AsyncSession,
    *,
    conversation: RagConversation,
    keep_last: int = 12,
) -> tuple[str, list[dict[str, str]]]:
    """Return decrypted compact notes and recent conversation turns."""
    encryptor = _get_encryptor()
    notes = _safe_decrypt(encryptor, conversation.summary_notes_encrypted)
    stmt = (
        select(RagMessage)
        .where(RagMessage.conversation_id == conversation.id)
        .order_by(RagMessage.created_at.desc())
        .limit(keep_last)
    )
    rows = list((await db.execute(stmt)).scalars().all())
    rows.reverse()
    turns = [
        {"role": row.role, "content": _safe_decrypt(encryptor, row.content_encrypted)}
        for row in rows
    ]
    return notes, turns


async def append_turn(
    db: AsyncSession,
    *,
    conversation: RagConversation,
    user_text: str,
    assistant_text: str,
    citations: list[RagCitation],
    warnings: list[str],
    crisis_level: str,
    uncertainty_flag: bool,
) -> None:
    """Persist encrypted user & assistant messages and increment turn counter."""
    encryptor = _get_encryptor()
    now = datetime.now(UTC)
    user_msg = RagMessage(
        conversation_id=conversation.id,
        role="user",
        content_encrypted=encryptor.encrypt_text(user_text),
        citations=[],
        safety_flags={},
        created_at=now,
    )
    assistant_msg = RagMessage(
        conversation_id=conversation.id,
        role="assistant",
        content_encrypted=encryptor.encrypt_text(assistant_text),
        citations=[c.model_dump() for c in citations],
        safety_flags={
            "crisis_level": crisis_level,
            "uncertainty_flag": uncertainty_flag,
            "warnings": warnings,
        },
        created_at=now + timedelta(milliseconds=1),
    )
    db.add(user_msg)
    db.add(assistant_msg)
    conversation.turn_count += 1
    conversation.updated_at = now
    await db.flush()


async def maybe_compact_conversation(
    db: AsyncSession,
    *,
    conversation: RagConversation,
    settings: Settings | None = None,
) -> bool:
    """Summarize older turns into encrypted PII-free notes when history exceeds cap."""
    cfg = settings or get_settings()
    rows = list(
        (
            await db.execute(
                select(RagMessage)
                .where(RagMessage.conversation_id == conversation.id)
                .order_by(RagMessage.created_at.asc())
            )
        )
        .scalars()
        .all()
    )
    if len(rows) <= cfg.RAG_COMPACT_THRESHOLD_MESSAGES:
        return False

    cutoff = len(rows) - cfg.RAG_COMPACT_KEEP_MESSAGES
    old_rows = rows[:cutoff]
    encryptor = _get_encryptor()
    existing_notes = _safe_decrypt(encryptor, conversation.summary_notes_encrypted)
    convo_text = "\n".join(
        f"{r.role}: {_safe_decrypt(encryptor, r.content_encrypted)[:400]}" for r in old_rows
    )

    prompt = (
        f"Existing context notes:\n{existing_notes or '(none)'}\n\n"
        "Fold the earlier conversation below into concise factual context notes (under 100 words, "
        "plain sentences). Capture ONLY general support topics, region/language preference, and "
        "which resources were already explained. NEVER include names, phone numbers, addresses, "
        "or identifying details.\n\n"
        f"Earlier conversation:\n{convo_text}"
    )
    try:
        summary = await llm_chat(
            [{"role": "user", "content": prompt}],
            max_tokens=240,
            temperature=0.0,
            priority="low",
            settings=cfg,
        )
    except LLMUnavailableError:
        return False

    if not summary or not summary.strip():
        return False

    conversation.summary_notes_encrypted = encryptor.encrypt_text(summary.strip()[:1200])
    old_ids = [r.id for r in old_rows]
    await db.execute(delete(RagMessage).where(RagMessage.id.in_(old_ids)))
    await db.flush()
    return True


async def list_conversations(
    db: AsyncSession,
    *,
    actor: ActorContext,
    limit: int = 25,
) -> list[RagConversationSummary]:
    """List conversations belonging to the current actor with decrypted titles."""
    stmt = (
        select(RagConversation)
        .where(
            RagConversation.subject_type == actor.subject_type,
            RagConversation.subject_id == actor.subject_id,
        )
        .order_by(RagConversation.updated_at.desc())
        .limit(limit)
    )
    rows = list((await db.execute(stmt)).scalars().all())
    encryptor = _get_encryptor()
    return [
        RagConversationSummary(
            id=row.id,
            title=_safe_decrypt(encryptor, row.title_encrypted) or "Support chat",
            lang=row.lang,
            turn_count=row.turn_count,
            expires_at=row.expires_at,
            created_at=row.created_at,
            updated_at=row.updated_at,
        )
        for row in rows
    ]


async def get_conversation_detail(
    db: AsyncSession,
    *,
    actor: ActorContext,
    conversation_id: uuid.UUID,
) -> RagConversationDetail:
    """Fetch and decrypt a single conversation owned by the actor."""
    conv = (
        await db.execute(
            select(RagConversation).where(
                RagConversation.id == conversation_id,
                RagConversation.subject_type == actor.subject_type,
                RagConversation.subject_id == actor.subject_id,
            )
        )
    ).scalar_one_or_none()
    if conv is None:
        raise NotFoundError("Conversation not found.")

    msgs = list(
        (
            await db.execute(
                select(RagMessage)
                .where(RagMessage.conversation_id == conv.id)
                .order_by(RagMessage.created_at.asc())
            )
        )
        .scalars()
        .all()
    )
    encryptor = _get_encryptor()
    items: list[RagMessageItem] = []
    for msg in msgs:
        flags: dict[str, Any] = msg.safety_flags or {}
        items.append(
            RagMessageItem(
                id=msg.id,
                role="assistant" if msg.role == "assistant" else "user",
                content=_safe_decrypt(encryptor, msg.content_encrypted),
                citations=[RagCitation.model_validate(c) for c in (msg.citations or [])],
                warnings=list(flags.get("warnings") or []),
                uncertainty_flag=bool(flags.get("uncertainty_flag", False)),
                created_at=msg.created_at,
            )
        )
    return RagConversationDetail(
        id=conv.id,
        title=_safe_decrypt(encryptor, conv.title_encrypted) or "Support chat",
        lang=conv.lang,
        turn_count=conv.turn_count,
        expires_at=conv.expires_at,
        messages=items,
    )


async def delete_conversation(
    db: AsyncSession,
    *,
    actor: ActorContext,
    conversation_id: uuid.UUID,
) -> None:
    """Immediately hard-delete a single conversation (survivor quick-clear)."""
    res = await db.execute(
        delete(RagConversation).where(
            RagConversation.id == conversation_id,
            RagConversation.subject_type == actor.subject_type,
            RagConversation.subject_id == actor.subject_id,
        )
    )
    if (res.rowcount or 0) == 0:
        raise NotFoundError("Conversation not found.")
    await record_audit_event(
        db,
        actor_type=actor.subject_type,
        actor_id=actor.subject_id,
        actor_role=actor.primary_role,
        action="rag.conversation_deleted",
        resource_type="rag_conversation",
        resource_id=conversation_id,
    )
    await db.commit()


async def delete_all_conversations(
    db: AsyncSession,
    *,
    actor: ActorContext,
) -> int:
    """Immediately hard-delete all RAG conversations for the current actor."""
    res = await db.execute(
        delete(RagConversation).where(
            RagConversation.subject_type == actor.subject_type,
            RagConversation.subject_id == actor.subject_id,
        )
    )
    deleted = int(res.rowcount or 0)
    await record_audit_event(
        db,
        actor_type=actor.subject_type,
        actor_id=actor.subject_id,
        actor_role=actor.primary_role,
        action="rag.history_cleared",
        resource_type="rag_conversation",
        metadata_safe={"deleted_count": deleted},
    )
    await db.commit()
    return deleted
