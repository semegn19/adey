"""Telegram bot command, callback, text, voice, and unsupported-media handlers."""

import io
import logging
from typing import cast

from telegram import Update
from telegram.constants import ChatAction, ChatType
from telegram.ext import ContextTypes

from app.core.database import AsyncSessionLocal
from app.core.i18n import SUPPORTED_LANGS
from app.modules.auth.schemas import SupportedLang
from app.modules.rag.brain import answer_rag_query
from app.modules.rag.memory import search_live_directory
from app.modules.rag.safety import detect_crisis, get_disclaimer
from app.modules.rag.schemas import RagChatRequest
from app.modules.rag.voice_io import synthesize_speech_in_memory, transcribe_audio_in_memory
from app.modules.telegram.templates import (
    CLEAR_TEXT,
    EMERGENCY_BLOCK,
    HELP_TEXT,
    LANGUAGE_PROMPT_TEXT,
    PRIVACY_TEXT,
    SERVICE_BUSY_TEXT,
    SERVICES_CALL_BEFORE_GO,
    SERVICES_CATEGORY_PROMPT,
    SERVICES_EMPTY_TEXT,
    SERVICES_NO_PHONE,
    SERVICES_REGION_PROMPT,
    SERVICES_RESULT_HEADER,
    START_INTRO,
    UNSUPPORTED_MEDIA_TEXT,
    VOICE_RETRY_TEXT,
    category_keyboard,
    category_label,
    format_rag_reply_for_telegram,
    language_keyboard,
    main_menu_keyboard,
    pick_template,
    region_keyboard,
    region_label,
    split_telegram_message,
)

logger = logging.getLogger(__name__)

# Ephemeral in-memory per-chat language preference only (zero DB/disk content logging, TG-8)
_CHAT_LANG: dict[int, SupportedLang] = {}


def _is_private(update: Update) -> bool:
    chat = update.effective_chat
    return chat is not None and chat.type == ChatType.PRIVATE


def _get_lang(chat_id: int | None) -> SupportedLang:
    if chat_id is None:
        return "en"
    return _CHAT_LANG.get(chat_id, "en")


async def _send_split_text(update: Update, text: str, reply_markup=None) -> None:
    msg = update.effective_message
    if msg is None:
        return
    chunks = split_telegram_message(text)
    for idx, chunk in enumerate(chunks):
        markup = reply_markup if idx == len(chunks) - 1 else None
        await msg.reply_text(chunk, reply_markup=markup)


async def _send_tts_if_available(update: Update, reply_text: str, lang: str) -> None:
    msg = update.effective_message
    if msg is None:
        return
    tts_bytes, tts_mime = await synthesize_speech_in_memory(reply_text, lang)
    if tts_bytes:
        voice_buf = io.BytesIO(tts_bytes)
        if tts_mime == "audio/wav":
            voice_buf.name = "adey_reply.wav"
            await msg.reply_audio(audio=voice_buf, title="Adey Support Audio")
        else:
            voice_buf.name = "adey_reply.mp3"
            await msg.reply_voice(voice=voice_buf)


async def _run_rag_and_reply(
    update: Update,
    *,
    message_text: str,
    lang_hint: SupportedLang | None = None,
    include_voice: bool = True,
) -> None:
    chat = update.effective_chat
    msg = update.effective_message
    if chat is None or msg is None:
        return

    eff_lang = lang_hint or _get_lang(chat.id)
    try:
        async with AsyncSessionLocal() as db:
            rag_res = await answer_rag_query(
                db,
                payload=RagChatRequest(
                    message=message_text,
                    lang=lang_hint if lang_hint in SUPPORTED_LANGS else _CHAT_LANG.get(chat.id),
                    save_history=False,
                    include_intro=False,
                ),
                actor=None,
            )
    except Exception:
        logger.warning("Telegram RAG query failed; invoking TG-12 resilient fallback.")
        crisis_alert, _ = detect_crisis(message_text, eff_lang)
        if crisis_alert.level != "none" and crisis_alert.banner:
            fallback = f"{crisis_alert.banner}\n\n{pick_template(EMERGENCY_BLOCK, eff_lang)}"
        else:
            fallback = pick_template(SERVICE_BUSY_TEXT, eff_lang)
        await _send_split_text(update, fallback)
        return

    formatted = format_rag_reply_for_telegram(
        reply=rag_res.reply,
        citations=rag_res.citations,
    )
    await _send_split_text(update, formatted)
    if include_voice:
        await _send_tts_if_available(update, rag_res.reply, rag_res.lang)


async def start_handler(update: Update, _context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_private(update):
        return
    chat = update.effective_chat
    lang = _get_lang(chat.id if chat else None)
    await _send_split_text(
        update,
        pick_template(START_INTRO, lang),
        reply_markup=main_menu_keyboard(lang),
    )


async def help_handler(update: Update, _context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_private(update):
        return
    lang = _get_lang(update.effective_chat.id if update.effective_chat else None)
    await _send_split_text(update, pick_template(HELP_TEXT, lang))


async def emergency_handler(update: Update, _context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_private(update):
        return
    lang = _get_lang(update.effective_chat.id if update.effective_chat else None)
    await _send_split_text(update, pick_template(EMERGENCY_BLOCK, lang))


async def privacy_handler(update: Update, _context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_private(update):
        return
    lang = _get_lang(update.effective_chat.id if update.effective_chat else None)
    await _send_split_text(update, pick_template(PRIVACY_TEXT, lang))


async def language_handler(update: Update, _context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_private(update):
        return
    msg = update.effective_message
    if msg is None:
        return
    await msg.reply_text(
        LANGUAGE_PROMPT_TEXT,
        reply_markup=language_keyboard(),
    )


async def services_handler(update: Update, _context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_private(update):
        return
    msg = update.effective_message
    if msg is None:
        return
    lang = _get_lang(update.effective_chat.id if update.effective_chat else None)
    await msg.reply_text(
        pick_template(SERVICES_REGION_PROMPT, lang),
        reply_markup=region_keyboard(lang),
    )


async def clear_handler(update: Update, _context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_private(update):
        return
    chat = update.effective_chat
    lang = _get_lang(chat.id if chat else None)
    if chat is not None:
        _CHAT_LANG.pop(chat.id, None)
    await _send_split_text(update, pick_template(CLEAR_TEXT, lang))


async def callback_handler(update: Update, _context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_private(update):
        return
    query = update.callback_query
    if query is None:
        return
    await query.answer()
    data = query.data or ""
    chat_id = update.effective_chat.id if update.effective_chat else None
    lang = _get_lang(chat_id)

    if data.startswith("lang:"):
        picked = data.split(":", 1)[1]
        if picked in SUPPORTED_LANGS and chat_id is not None:
            _CHAT_LANG[chat_id] = cast(SupportedLang, picked)
            lang = _CHAT_LANG[chat_id]
        await query.edit_message_text(
            pick_template(START_INTRO, lang),
            reply_markup=main_menu_keyboard(lang),
        )
        return

    if data == "menu:language":
        await query.edit_message_text(
            LANGUAGE_PROMPT_TEXT,
            reply_markup=language_keyboard(),
        )
        return
    if data == "menu:emergency":
        await _send_split_text(update, pick_template(EMERGENCY_BLOCK, lang))
        return
    if data == "menu:privacy":
        await _send_split_text(update, pick_template(PRIVACY_TEXT, lang))
        return
    if data == "menu:help":
        await _send_split_text(update, pick_template(HELP_TEXT, lang))
        return
    if data == "menu:services":
        await query.edit_message_text(
            pick_template(SERVICES_REGION_PROMPT, lang),
            reply_markup=region_keyboard(lang),
        )
        return

    if data.startswith("svc_reg:"):
        region = data.split(":", 1)[1]
        await query.edit_message_text(
            pick_template(SERVICES_CATEGORY_PROMPT, lang).format(
                region=region_label(region, lang)
            ),
            reply_markup=category_keyboard(region, lang),
        )
        return

    if data.startswith("svc_cat:"):
        _, region, category = data.split(":", 2)
        cat_query = region if category == "all" else f"{region} {category.replace('_', ' ')}"
        try:
            async with AsyncSessionLocal() as db:
                hits = await search_live_directory(
                    db,
                    queries=[cat_query],
                    region=region,
                    limit=8,
                )
        except Exception:
            logger.warning("Telegram /services directory lookup failed; sending fallback.")
            await _send_split_text(update, pick_template(SERVICE_BUSY_TEXT, lang))
            return

        if category != "all":
            filtered = [h for h in hits if h.category == category]
            if filtered:
                hits = filtered

        loc_region = region_label(region, lang)
        if not hits:
            await _send_split_text(
                update,
                f"{pick_template(SERVICES_EMPTY_TEXT, lang).format(region=loc_region)}\n\n"
                f"ℹ️ {get_disclaimer(lang)}",
            )
            return

        lines = [pick_template(SERVICES_RESULT_HEADER, lang).format(region=loc_region)]
        no_phone_txt = pick_template(SERVICES_NO_PHONE, lang)
        footer_txt = pick_template(SERVICES_CALL_BEFORE_GO, lang)
        for h in hits[:5]:
            phones = ", ".join(h.phones) if h.phones else no_phone_txt
            loc = f"{region_label(h.region, lang)}{', ' + h.city if h.city else ''}"
            cat_txt = category_label(h.category, lang)
            lines.append(
                f"• {h.name} ({cat_txt}) — {loc}\n"
                f"  📞 {phones}\n"
                f"  ℹ️ {h.services_summary or footer_txt} | {footer_txt}"
            )
        lines.append(f"ℹ️ {get_disclaimer(lang)}")
        await _send_split_text(update, "\n\n".join(lines))


async def text_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_private(update):
        return
    msg = update.effective_message
    if msg is None or not msg.text:
        return
    chat = update.effective_chat
    if chat is not None:
        await context.bot.send_chat_action(chat_id=chat.id, action=ChatAction.TYPING)
    await _run_rag_and_reply(update, message_text=msg.text, include_voice=True)


async def voice_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_private(update):
        return
    msg = update.effective_message
    chat = update.effective_chat
    if msg is None:
        return
    media = msg.voice or msg.audio
    if media is None:
        return

    if chat is not None:
        await context.bot.send_chat_action(chat_id=chat.id, action=ChatAction.TYPING)

    lang = _get_lang(chat.id if chat else None)
    try:
        tg_file = await context.bot.get_file(media.file_id)
        buf = io.BytesIO()
        await tg_file.download_to_memory(out=buf)
        audio_bytes = buf.getvalue()
        mime_type = getattr(media, "mime_type", None) or "audio/ogg"
        stt = await transcribe_audio_in_memory(audio_bytes, mime_type, lang_hint=lang)
    except Exception:
        logger.warning("Telegram voice download/STT failed; returning safe retry prompt.")
        await _send_split_text(update, pick_template(VOICE_RETRY_TEXT, lang))
        return

    if not stt["transcript"] or stt["confidence"] == "low":
        await _send_split_text(update, pick_template(VOICE_RETRY_TEXT, lang))
        return

    detected = stt["detected_lang"]
    lang_hint: SupportedLang = (
        cast(SupportedLang, detected) if detected in SUPPORTED_LANGS else lang
    )
    await _run_rag_and_reply(
        update,
        message_text=stt["transcript"],
        lang_hint=lang_hint,
        include_voice=True,
    )


async def unsupported_media_handler(update: Update, _context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_private(update):
        return
    lang = _get_lang(update.effective_chat.id if update.effective_chat else None)
    await _send_split_text(update, pick_template(UNSUPPORTED_MEDIA_TEXT, lang))
