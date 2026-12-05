"""Run the BRUH-Enat Telegram bot in local long-polling mode."""

import logging

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.modules.telegram.bot import build_telegram_application

logger = logging.getLogger(__name__)


def main() -> None:
    settings = get_settings()
    configure_logging(debug=settings.DEBUG)
    if not settings.TELEGRAM_BOT_TOKEN:
        raise SystemExit(
            "TELEGRAM_BOT_TOKEN is not set. Add it to Backend/adey-app/backend/.env first."
        )
    logger.info("Starting BRUH-Enat Telegram bot in long-polling mode (private chats only).")
    application = build_telegram_application(settings.TELEGRAM_BOT_TOKEN)
    application.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
