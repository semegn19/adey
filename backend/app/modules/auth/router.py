"""Auth, guest session, and profile API endpoints."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Body, Depends, Header, Query, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.notifications import NotificationAdapter
from app.adapters.storage import StorageAdapter, get_storage_adapter
from app.core.audit import record_audit_event
from app.core.config import get_settings
from app.core.database import get_db
from app.core.dependencies import (
    ActorContext,
    require_reauthenticated_user,
    require_registered_user,
)
from app.core.exceptions import ConflictError, UnauthorizedError
from app.core.i18n import pick_language
from app.core.rate_limit import RateLimiter, get_client_ip
from app.core.security import hash_token, verify_password
from app.modules.auth.governance import delete_user_account, export_user_data
from app.modules.auth.models import PublicProfile
from app.modules.auth.schemas import (
    DeleteAccountRequest,
    GuestSessionRequest,
    GuestSessionResponse,
    LoginRequest,
    LogoutRequest,
    PasswordResetAcceptedResponse,
    PasswordResetConfirmRequest,
    PasswordResetConfirmResponse,
    PasswordResetRequest,
    PrivateAccountResponse,
    PublicProfileResponse,
    RefreshRequest,
    RegisterRequest,
    SafetyPledgeResponse,
    StepUpRequest,
    StepUpResponse,
    TokenPairResponse,
    UpdatePrivateAccountRequest,
    UpdatePublicProfileRequest,
)
from app.modules.auth.service import (
    accept_safety_pledge,
    confirm_password_reset,
    get_password_reset_accepted_message,
    get_public_profile_view,
    get_safety_pledge_notice,
    issue_guest_session,
    issue_step_up_token,
    login_user,
    logout_token,
    quick_lock_user_sessions,
    register_user,
    request_password_reset,
    rotate_refresh_token,
)
from app.modules.trusted_contacts.router import get_notification_adapter

auth_router = APIRouter(prefix="/auth", tags=["auth"])
profile_router = APIRouter(tags=["profiles"])


@auth_router.post("/guest", response_model=GuestSessionResponse)
async def create_guest_session(
    db: Annotated[AsyncSession, Depends(get_db)],
    payload: GuestSessionRequest | None = None,
) -> GuestSessionResponse:
    """Issue a zero-PII guest JWT for accessing designated public features (FR-001)."""
    lang = payload.preferred_lang if payload else "en"
    response = issue_guest_session(preferred_lang=lang)
    try:
        await record_audit_event(
            db,
            actor_type="guest",
            actor_id=None,
            actor_role="guest",
            action="auth.guest_issued",
            resource_type="guest_session",
            metadata_safe={"preferred_lang": lang},
        )
        await db.commit()
    except Exception:
        pass
    return response


@auth_router.post(
    "/register",
    response_model=TokenPairResponse,
    status_code=status.HTTP_201_CREATED,
)
async def register(
    payload: RegisterRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> TokenPairResponse:
    """Register with phone (primary) and/or email + password and pseudonymous public handle."""
    return await register_user(db, payload)


@auth_router.post("/login", response_model=TokenPairResponse)
async def login(
    request: Request,
    payload: LoginRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> TokenPairResponse | JSONResponse:
    """Authenticate using phone or email + password with brute-force lockout."""
    settings = get_settings()
    limiter: RateLimiter | None = getattr(request.app.state, "rate_limiter", None)
    lock_key = f"login:{get_client_ip(request)}:{payload.identifier.strip().lower()}"
    if limiter is not None:
        remaining = await limiter.get_lockout_remaining(lock_key)
        if remaining > 0:
            return JSONResponse(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                content={
                    "error": {
                        "code": "login_temporarily_locked",
                        "message": "Too many failed login attempts. Try again later.",
                        "details": {"retry_after_seconds": remaining},
                    }
                },
                headers={"Retry-After": str(remaining)},
            )
    try:
        tokens = await login_user(db, identifier=payload.identifier, password=payload.password)
    except UnauthorizedError:
        if limiter is not None:
            await limiter.record_failed_attempt(
                lock_key,
                max_attempts=settings.LOGIN_MAX_FAILED_ATTEMPTS,
                lockout_seconds=settings.LOGIN_LOCKOUT_SECONDS,
            )
        raise
    if limiter is not None:
        await limiter.clear_failed_attempts(lock_key)
    return tokens


@auth_router.post("/refresh", response_model=TokenPairResponse)
async def refresh(
    payload: RefreshRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> TokenPairResponse:
    """Rotate refresh token from JSON body."""
    return await rotate_refresh_token(db, raw_refresh_token=payload.refresh_token)


@auth_router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    payload: LogoutRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> None:
    """Revoke the provided refresh token."""
    await logout_token(db, raw_refresh_token=payload.refresh_token)


@auth_router.post("/quick-lock")
async def quick_lock(
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict[str, int | str]:
    """Revoke all active refresh token families for the user (Quick Exit support)."""
    assert actor.account is not None
    revoked_count = await quick_lock_user_sessions(db, account=actor.account)
    return {"status": "locked", "revoked_sessions": revoked_count}


@auth_router.post("/safety-pledge", response_model=SafetyPledgeResponse)
async def submit_safety_pledge(
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    lang: Annotated[str | None, Query()] = None,
    accept_language: Annotated[str | None, Header(alias="Accept-Language")] = None,
) -> SafetyPledgeResponse:
    """Record explicit acknowledgement of safety pledge and FR-011/FR-072 notice."""
    assert actor.account is not None
    accepted_at = await accept_safety_pledge(db, account=actor.account)
    resolved_lang = pick_language(
        lang_param=lang,
        accept_language=accept_language,
        actor_lang=actor.preferred_lang,
    )
    return SafetyPledgeResponse(
        accepted_at=accepted_at,
        notice=get_safety_pledge_notice(resolved_lang),
    )


@auth_router.post("/step-up", response_model=StepUpResponse)
async def verify_step_up(
    payload: StepUpRequest,
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> StepUpResponse:
    """Re-verify the user's current password to authorize sensitive exports or deletions."""
    assert actor.account is not None
    token, expires_in = await issue_step_up_token(
        db,
        account=actor.account,
        current_password=payload.current_password,
    )
    return StepUpResponse(step_up_token=token, expires_in=expires_in)


@auth_router.post(
    "/password-reset/request",
    response_model=PasswordResetAcceptedResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def request_password_reset_endpoint(
    request: Request,
    payload: PasswordResetRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    notifier: Annotated[NotificationAdapter, Depends(get_notification_adapter)],
    lang: Annotated[str | None, Query()] = None,
    accept_language: Annotated[str | None, Header(alias="Accept-Language")] = None,
) -> PasswordResetAcceptedResponse:
    """Always return an identical 202 response so reset cannot enumerate accounts."""
    limiter: RateLimiter | None = getattr(request.app.state, "rate_limiter", None)
    should_dispatch = True
    if limiter is not None:
        id_digest = hash_token(payload.identifier.strip().lower())
        res = await limiter.check_rate_limit(
            f"pwdreset:{id_digest}",
            limit=3,
            window_seconds=900,
        )
        should_dispatch = res.allowed
    if should_dispatch:
        await request_password_reset(db, identifier=payload.identifier, notifier=notifier)
    resolved_lang = pick_language(lang_param=lang, accept_language=accept_language)
    return PasswordResetAcceptedResponse(
        message=get_password_reset_accepted_message(resolved_lang)
    )


@auth_router.post("/password-reset/confirm", response_model=PasswordResetConfirmResponse)
async def confirm_password_reset_endpoint(
    payload: PasswordResetConfirmRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PasswordResetConfirmResponse:
    """Complete password recovery and revoke all prior sessions."""
    await confirm_password_reset(
        db,
        raw_token=payload.token,
        new_password=payload.new_password,
    )
    return PasswordResetConfirmResponse()


@profile_router.get("/me/account", response_model=PrivateAccountResponse)
async def get_my_account(
    actor: Annotated[ActorContext, Depends(require_registered_user)],
) -> PrivateAccountResponse:
    """Return private account settings for the current user only."""
    assert actor.account is not None
    acc = actor.account
    return PrivateAccountResponse(
        id=acc.id,
        phone=acc.phone,
        email=acc.email,
        roles=list(acc.roles),
        is_fayda_verified_dummy=acc.is_fayda_verified_dummy,
        safety_pledge_accepted_at=acc.safety_pledge_accepted_at,
        preferred_lang=acc.preferred_lang,
        camouflage_enabled=acc.camouflage_enabled,
        has_duress_pin=acc.duress_pin_hash is not None,
        created_at=acc.created_at,
    )


@profile_router.patch("/me/account", response_model=PrivateAccountResponse)
async def update_my_account(
    payload: UpdatePrivateAccountRequest,
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PrivateAccountResponse:
    """Update private account preferences."""
    assert actor.account is not None
    acc = actor.account
    if payload.preferred_lang is not None:
        acc.preferred_lang = payload.preferred_lang
    if payload.camouflage_enabled is not None:
        acc.camouflage_enabled = payload.camouflage_enabled
    await db.commit()
    await db.refresh(acc)
    return PrivateAccountResponse(
        id=acc.id,
        phone=acc.phone,
        email=acc.email,
        roles=list(acc.roles),
        is_fayda_verified_dummy=acc.is_fayda_verified_dummy,
        safety_pledge_accepted_at=acc.safety_pledge_accepted_at,
        preferred_lang=acc.preferred_lang,
        camouflage_enabled=acc.camouflage_enabled,
        has_duress_pin=acc.duress_pin_hash is not None,
        created_at=acc.created_at,
    )


@profile_router.get("/me/export")
async def export_my_account_data(
    actor: Annotated[ActorContext, Depends(require_reauthenticated_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict:
    """Return a portable JSON export of the authenticated user's own data."""
    assert actor.account is not None
    return await export_user_data(db, account=actor.account)


@profile_router.delete("/me/account")
async def delete_my_account(
    request: Request,
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    storage: Annotated[StorageAdapter, Depends(get_storage_adapter)],
    payload: Annotated[DeleteAccountRequest | None, Body()] = None,
) -> dict[str, bool]:
    """Permanently delete the authenticated account after verifying current credentials."""
    assert actor.account is not None
    if payload is not None and payload.current_password is not None:
        if not verify_password(payload.current_password, actor.account.password_hash):
            raise UnauthorizedError("Current password is incorrect.", code="reauth_required")
    else:
        await require_reauthenticated_user(request, actor)
    await delete_user_account(db, storage, account=actor.account)
    return {"deleted": True}


@profile_router.get("/me/public-profile", response_model=PublicProfileResponse)
async def get_my_public_profile(
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PublicProfileResponse:
    """Return the authenticated user's own pseudonymous public profile."""
    profile = (
        await db.execute(select(PublicProfile).where(PublicProfile.user_id == actor.subject_id))
    ).scalar_one()
    return await get_public_profile_view(db, profile_id=profile.id)


@profile_router.patch("/me/public-profile", response_model=PublicProfileResponse)
async def update_my_public_profile(
    payload: UpdatePublicProfileRequest,
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PublicProfileResponse:
    """Update pseudonym handle, avatar seed, or bio."""
    profile = (
        await db.execute(select(PublicProfile).where(PublicProfile.user_id == actor.subject_id))
    ).scalar_one()
    if (
        payload.pseudonym_handle is not None
        and payload.pseudonym_handle != profile.pseudonym_handle
    ):
        taken = (
            await db.execute(
                select(PublicProfile.id).where(
                    PublicProfile.pseudonym_handle == payload.pseudonym_handle
                )
            )
        ).scalar_one_or_none()
        if taken is not None:
            raise ConflictError("That pseudonym handle is already in use.")
        profile.pseudonym_handle = payload.pseudonym_handle
    if payload.avatar_seed is not None:
        profile.avatar_seed = payload.avatar_seed
    if payload.bio is not None:
        profile.bio = payload.bio
    await db.commit()
    return await get_public_profile_view(db, profile_id=profile.id)


@profile_router.get("/profiles/{profile_id}", response_model=PublicProfileResponse)
async def get_public_profile(
    profile_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PublicProfileResponse:
    """Publicly fetch a user's pseudonymous profile without exposing private account info."""
    return await get_public_profile_view(db, profile_id=profile_id)
