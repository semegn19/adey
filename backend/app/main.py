"""FastAPI application entrypoint."""

import asyncio
import contextlib
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import engine, get_db
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging
from app.core.rate_limit import RateLimitMiddleware, build_rate_limiter
from app.core.waf import SecurityHeadersAndWAFMiddleware
from app.modules.analytics.router import analytics_router
from app.modules.auth.router import auth_router, profile_router
from app.modules.community.router import (
    circles_router,
    moderator_router,
    posts_router,
    reports_router,
)
from app.modules.consent.router import router as consent_router
from app.modules.diary.router import diary_router
from app.modules.directory.router import directory_router, verifier_directory_router
from app.modules.educational.router import educational_router, verifier_educational_router
from app.modules.institutions.router import (
    admin_reviews_router,
    directory_reviews_router,
    institution_router,
)
from app.modules.location.router import location_router
from app.modules.messaging.router import messaging_router
from app.modules.rag.router import admin_rag_router, rag_router
from app.modules.resources.router import resources_router, verifier_resources_router
from app.modules.retention.router import retention_router
from app.modules.retention.worker import retention_worker_loop
from app.modules.safety.router import safety_router
from app.modules.self_care.router import (
    admin_self_care_router,
    assessment_router,
    self_care_router,
)
from app.modules.sessions.router import sessions_router
from app.modules.telegram.router import telegram_router
from app.modules.trusted_contacts.router import trusted_contacts_router
from app.modules.verification.router import verification_router, verifier_router
from app.modules.voice.router import voice_router
from app.modules.walking_buddy.router import walking_buddy_router


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Manage application startup and shutdown resources."""
    settings = get_settings()
    configure_logging(debug=settings.DEBUG)
    settings.LOCAL_STORAGE_DIR.mkdir(parents=True, exist_ok=True)
    retention_task: asyncio.Task[None] | None = None
    if settings.ENABLE_RETENTION_WORKER and settings.APP_ENV != "test":
        retention_task = asyncio.create_task(
            retention_worker_loop(settings.RETENTION_SWEEP_INTERVAL_SECONDS)
        )
    try:
        yield
    finally:
        if retention_task is not None:
            retention_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await retention_task
        await engine.dispose()


def create_app() -> FastAPI:
    """Build and configure the FastAPI application instance."""
    settings = get_settings()
    app = FastAPI(
        title=settings.APP_NAME,
        version="0.1.0",
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
    )

    limiter = build_rate_limiter(settings)
    app.state.rate_limiter = limiter

    if settings.APP_ENV == "production":
        app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.TRUSTED_HOSTS)

    app.add_middleware(SecurityHeadersAndWAFMiddleware, settings=settings)
    app.add_middleware(RateLimitMiddleware, limiter=limiter, settings=settings)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    register_exception_handlers(app)

    api_prefix = settings.API_V1_PREFIX
    app.include_router(auth_router, prefix=api_prefix)
    app.include_router(profile_router, prefix=api_prefix)
    app.include_router(consent_router, prefix=api_prefix)
    app.include_router(verification_router, prefix=api_prefix)
    app.include_router(verifier_router, prefix=api_prefix)
    app.include_router(directory_router, prefix=api_prefix)
    app.include_router(verifier_directory_router, prefix=api_prefix)
    app.include_router(resources_router, prefix=api_prefix)
    app.include_router(verifier_resources_router, prefix=api_prefix)
    app.include_router(self_care_router, prefix=api_prefix)
    app.include_router(admin_self_care_router, prefix=api_prefix)
    app.include_router(assessment_router, prefix=api_prefix)
    app.include_router(circles_router, prefix=api_prefix)
    app.include_router(posts_router, prefix=api_prefix)
    app.include_router(reports_router, prefix=api_prefix)
    app.include_router(moderator_router, prefix=api_prefix)
    app.include_router(educational_router, prefix=api_prefix)
    app.include_router(verifier_educational_router, prefix=api_prefix)
    app.include_router(messaging_router, prefix=api_prefix)
    app.include_router(diary_router, prefix=api_prefix)
    app.include_router(trusted_contacts_router, prefix=api_prefix)
    app.include_router(institution_router, prefix=api_prefix)
    app.include_router(directory_reviews_router, prefix=api_prefix)
    app.include_router(admin_reviews_router, prefix=api_prefix)
    app.include_router(sessions_router, prefix=api_prefix)
    app.include_router(analytics_router, prefix=api_prefix)
    app.include_router(location_router, prefix=api_prefix)
    app.include_router(safety_router, prefix=api_prefix)
    app.include_router(walking_buddy_router, prefix=api_prefix)
    app.include_router(voice_router, prefix=api_prefix)
    app.include_router(rag_router, prefix=api_prefix)
    app.include_router(admin_rag_router, prefix=api_prefix)
    app.include_router(retention_router, prefix=api_prefix)
    if settings.TELEGRAM_BOT_TOKEN:
        app.include_router(telegram_router, prefix=api_prefix)

    @app.get("/health", tags=["system"])
    async def health_check(
        db: Annotated[AsyncSession, Depends(get_db)],
    ) -> dict[str, str]:
        """Verify service liveness and PostgreSQL connectivity."""
        await db.execute(text("SELECT 1"))
        return {"status": "ok", "database": "connected", "env": settings.APP_ENV}

    return app


app = create_app()
