"""Telegram Application builder registering private-chat-only handlers (TG-4)."""

from telegram import BotCommand, MenuButtonCommands
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    MessageHandler,
    filters,
)

from app.modules.telegram.handlers import (
    callback_handler,
    clear_handler,
    emergency_handler,
    help_handler,
    language_handler,
    privacy_handler,
    services_handler,
    start_handler,
    text_handler,
    unsupported_media_handler,
    voice_handler,
)

BOT_COMMANDS: list[BotCommand] = [
    BotCommand("start", "Open main menu & privacy notice"),
    BotCommand("emergency", "Emergency hotlines (7711, 991, 907)"),
    BotCommand("services", "Find verified support centers"),
    BotCommand("language", "Switch language (EN/AM/OM/TI/SO)"),
    BotCommand("privacy", "Privacy & how to delete chat"),
    BotCommand("help", "How to use this bot"),
    BotCommand("clear", "Reset session language"),
]


BOT_DESCRIPTION = (
    "Daily Care Notes — private wellbeing & support assistant.\n\n"
    "1️⃣ Ask questions by text or voice (EN, AM, OM, TI, SO)\n"
    "2️⃣ Emergency hotlines (7711, 991, 907)\n"
    "3️⃣ Find verified support centers by region\n"
    "4️⃣ Zero message or audio logging on our server\n\n"
    "Tap START below to begin 👇"
)

BOT_SHORT_DESCRIPTION = "Private wellbeing & support assistant (EN, AM, OM, TI, SO)."


async def _post_init(application: Application) -> None:
    """Register the native Telegram Menu button, commands, and new-user description."""
    await application.bot.set_my_commands(BOT_COMMANDS)
    await application.bot.set_chat_menu_button(menu_button=MenuButtonCommands())
    await application.bot.set_my_description(description=BOT_DESCRIPTION)
    await application.bot.set_my_short_description(short_description=BOT_SHORT_DESCRIPTION)


def build_telegram_application(token: str) -> Application:
    """Create a configured python-telegram-bot Application with private-chat filters."""
    app = Application.builder().token(token).post_init(_post_init).build()
    private = filters.ChatType.PRIVATE

    app.add_handler(CommandHandler("start", start_handler, filters=private))
    app.add_handler(CommandHandler("help", help_handler, filters=private))
    app.add_handler(CommandHandler("emergency", emergency_handler, filters=private))
    app.add_handler(CommandHandler("privacy", privacy_handler, filters=private))
    app.add_handler(CommandHandler("language", language_handler, filters=private))
    app.add_handler(CommandHandler("services", services_handler, filters=private))
    app.add_handler(CommandHandler("clear", clear_handler, filters=private))

    app.add_handler(CallbackQueryHandler(callback_handler))

    app.add_handler(MessageHandler(private & (filters.VOICE | filters.AUDIO), voice_handler))
    app.add_handler(
        MessageHandler(
            private
            & (
                filters.PHOTO
                | filters.Sticker.ALL
                | filters.Document.ALL
                | filters.VIDEO
                | filters.LOCATION
                | filters.CONTACT
            ),
            unsupported_media_handler,
        )
    )
    app.add_handler(MessageHandler(private & filters.TEXT & ~filters.COMMAND, text_handler))
    return app
