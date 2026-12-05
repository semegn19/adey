"""Optional FastAPI webhook endpoint for Telegram bot updates."""

import hmac
from functools import lru_cache

from fastapi import APIRouter, Header, Request, status
from telegram import Update
from telegram.ext import Application

from app.core.config import get_settings
from app.core.exceptions import ForbiddenError
from app.modules.telegram.bot import build_telegram_application

telegram_router = APIRouter(prefix="/telegram", tags=["telegram"])


@lru_cache
def _get_webhook_app(token: str) -> Application:
    return build_telegram_application(token)


@telegram_router.post("/webhook", status_code=status.HTTP_200_OK)
async def telegram_webhook(
    request: Request,
    x_telegram_bot_api_secret_token: str | None = Header(default=None),
) -> dict[str, bool]:
    """Receive Telegram webhook updates securely when TELEGRAM_BOT_TOKEN is configured."""
    settings = get_settings()
    if settings.TELEGRAM_WEBHOOK_SECRET:
        provided = x_telegram_bot_api_secret_token or ""
        if not hmac.compare_digest(provided, settings.TELEGRAM_WEBHOOK_SECRET):
            raise ForbiddenError("Invalid Telegram webhook secret.", code="invalid_webhook_secret")

    tg_app = _get_webhook_app(settings.TELEGRAM_BOT_TOKEN)
    if not getattr(tg_app, "_initialized", False):
        await tg_app.initialize()

    payload = await request.json()
    update = Update.de_json(payload, tg_app.bot)
    if update is not None:
        await tg_app.process_update(update)
    return {"ok": True}
