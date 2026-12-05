"""FastAPI dependencies for auth, RBAC, restricted-feature eligibility, and consent."""

import uuid
from collections.abc import Callable, Coroutine
from dataclasses import dataclass
from typing import Annotated, Any

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.exceptions import ConsentRequiredError, ForbiddenError, UnauthorizedError
from app.core.security import decode_jwt_token, verify_password
from app.modules.auth.models import UserAccount
from app.modules.consent.service import has_active_consent

_bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(slots=True)
class ActorContext:
    """Resolved request actor, supporting both guest tokens and registered accounts."""

    subject_type: str  # "guest" | "user"
    subject_id: uuid.UUID
    roles: frozenset[str]
    preferred_lang: str
    account: UserAccount | None = None

    @property
    def primary_role(self) -> str:
        if "admin" in self.roles:
            return "admin"
        return next(iter(sorted(self.roles)), self.subject_type)


async def get_current_actor(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ActorContext:
    """Authenticate either a registered access JWT or a guest session JWT."""
    if credentials is None or not credentials.credentials:
        raise UnauthorizedError("Authentication token is required.")

    payload = decode_jwt_token(credentials.credentials)
    token_type = payload.get("type")
    sub = payload.get("sub")
    if not isinstance(sub, str):
        raise UnauthorizedError("Token subject is invalid.")

    if token_type == "guest":
        try:
            guest_uuid = uuid.UUID(sub.removeprefix("guest:"))
        except ValueError as exc:
            raise UnauthorizedError("Invalid guest token subject.") from exc
        return ActorContext(
            subject_type="guest",
            subject_id=guest_uuid,
            roles=frozenset({"guest"}),
            preferred_lang=str(payload.get("lang", "en")),
            account=None,
        )

    if token_type == "access":
        try:
            user_uuid = uuid.UUID(sub)
        except ValueError as exc:
            raise UnauthorizedError("Invalid user token subject.") from exc

        account = (
            await db.execute(select(UserAccount).where(UserAccount.id == user_uuid))
        ).scalar_one_or_none()
        if account is None or not account.is_active:
            raise UnauthorizedError("Account is inactive or no longer exists.")
        if payload.get("tv") != account.token_version:
            raise UnauthorizedError("Session has been revoked.")

        return ActorContext(
            subject_type="user",
            subject_id=account.id,
            roles=frozenset(account.roles),
            preferred_lang=account.preferred_lang,
            account=account,
        )

    raise UnauthorizedError("Unsupported token type.")


async def get_optional_actor(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ActorContext | None:
    """Resolve actor if Bearer token is provided; return None for unauthenticated visitors."""
    if credentials is None or not credentials.credentials:
        return None
    return await get_current_actor(credentials, db)


async def require_registered_user(
    actor: Annotated[ActorContext, Depends(get_current_actor)],
) -> ActorContext:
    """Reject guest tokens on endpoints requiring a registered user account."""
    if actor.subject_type != "user" or actor.account is None:
        raise ForbiddenError("A registered account is required for this feature.")
    return actor


async def require_reauthenticated_user(
    request: Request,
    actor: Annotated[ActorContext, Depends(require_registered_user)],
) -> ActorContext:
    """Require fresh password re-auth or a short-lived step-up token for sensitive actions."""
    account = actor.account
    assert account is not None

    step_up_token = request.headers.get("X-Step-Up-Token", "").strip()
    if step_up_token:
        payload = decode_jwt_token(step_up_token, expected_type="step_up")
        if payload.get("sub") != str(account.id) or payload.get("tv") != account.token_version:
            raise UnauthorizedError(
                "Step-up verification is invalid or expired.",
                code="reauth_required",
            )
        return actor

    reauth_password = request.headers.get("X-Reauth-Password", "")
    if reauth_password and verify_password(reauth_password, account.password_hash):
        return actor

    raise UnauthorizedError(
        "Current password re-authentication is required for this action.",
        code="reauth_required",
    )


async def require_not_suspended(
    actor: Annotated[ActorContext, Depends(require_registered_user)],
) -> ActorContext:
    """Block community posting/messaging while a user is under temporary suspension."""
    from datetime import UTC, datetime

    acc = actor.account
    assert acc is not None
    if acc.moderation_status == "banned":
        raise ForbiddenError("Your account has been permanently blocked from community actions.")
    if acc.suspended_until is not None and acc.suspended_until > datetime.now(UTC):
        raise ForbiddenError(
            "Your account is temporarily suspended from community actions.",
            code="account_suspended",
        )
    return actor


def require_roles(
    *allowed_roles: str,
) -> Callable[[ActorContext], Coroutine[Any, Any, ActorContext]]:
    """Build a server-side RBAC dependency (NFR-002)."""
    allowed = frozenset(allowed_roles)

    async def _guard(
        actor: Annotated[ActorContext, Depends(require_registered_user)],
    ) -> ActorContext:
        if not (actor.roles & allowed):
            raise ForbiddenError("You do not have permission to perform this action.")
        return actor

    return _guard


async def require_restricted_eligible(
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ActorContext:
    """Ensure the user meets Walking Buddy / restricted safety prerequisites (FR-071).

    Requires:
    1. Seeded dummy Fayda-verified status (hackathon prototype per FR-010)
    2. Explicit safety-pledge acceptance
    3. At least 1 confirmed emergency/trusted contact
    """
    from app.modules.trusted_contacts.service import count_confirmed_trusted_contacts

    account = actor.account
    assert account is not None
    if not account.is_fayda_verified_dummy:
        raise ForbiddenError(
            "Restricted safety features require Fayda-verified eligibility.",
            code="fayda_eligibility_required",
        )
    if account.safety_pledge_accepted_at is None:
        raise ForbiddenError(
            "You must acknowledge the safety pledge before using this feature.",
            code="safety_pledge_required",
        )
    confirmed_count = await count_confirmed_trusted_contacts(db, account.id)
    if confirmed_count < 1:
        raise ForbiddenError(
            "At least one confirmed trusted contact is required before using this feature.",
            code="trusted_contact_required",
        )
    return actor


def require_consent(
    purpose: str,
) -> Callable[[ActorContext, AsyncSession], Coroutine[Any, Any, ActorContext]]:
    """Enforce active, unwithdrawn user/guest consent for a specific purpose (FR-153)."""

    async def _guard(
        actor: Annotated[ActorContext, Depends(get_current_actor)],
        db: Annotated[AsyncSession, Depends(get_db)],
    ) -> ActorContext:
        granted = await has_active_consent(
            db,
            subject_type=actor.subject_type,
            subject_id=actor.subject_id,
            purpose=purpose,
        )
        if not granted:
            raise ConsentRequiredError(
                f"Explicit consent for '{purpose}' is required before proceeding.",
                details={"purpose": purpose},
            )
        return actor

    return _guard
