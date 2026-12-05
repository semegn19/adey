"""Auth, token rotation, pseudonym profile, and quick-lock business logic."""

import secrets
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.notifications import NotificationAdapter
from app.core.audit import record_audit_event
from app.core.config import get_settings
from app.core.exceptions import ConflictError, NotFoundError, UnauthorizedError
from app.core.security import (
    create_jwt_token,
    generate_refresh_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.modules.auth.models import (
    PasswordResetToken,
    PublicProfile,
    RefreshToken,
    UserAccount,
)
from app.modules.auth.schemas import (
    GuestSessionResponse,
    PublicProfileResponse,
    RegisterRequest,
    SupportedLang,
    TokenPairResponse,
)
from app.modules.auth.utils import generate_pseudonym_handle, normalize_phone
from app.modules.verification.models import ProfessionalProfile

SAFETY_PLEDGE_NOTICE_I18N: dict[str, str] = {
    "en": (
        "Identity verification confirms demo eligibility only and never guarantees that any "
        "participant is safe or trustworthy (FR-011, FR-072). Always share routes with caution."
    ),
    "am": (
        "የማንነት ማረጋገጫ የፕሮቶታይፕ ብቁነትን ብቻ የሚያረጋግጥ ሲሆን ማንም ተሳታፊ ደህንነቱ የተጠበቀ ወይም ታማኝ "
        "መሆኑን ዋስትና አይሰጥም (FR-011, FR-072)። ሁልጊዜም መንገዶችን በጥንቃቄ ያጋሩ።"
    ),
    "om": (
        "Mirkaneessuun eenyummaa gahumsa pirootootaayippii qofa mirkaneessa malee hirmaataan kamuu "
        "nageenyaa fi amanamummaa qabaachuu isaa wabii hin kennu (FR-011, FR-072). Yeroo hunda karaa of eeggannoon qoodi."
    ),
    "ti": (
        "መረጋገጺ መንነት ብቕዓት ናይዚ መርኣዪ ጥራይ የረጋግጽ እምበር ዝኾነ ተሳታፊ ድሕንነቱ ዝተሓለወ ወይ እሙን "
        "ምዃኑ ኣይውሕስን (FR-011, FR-072)። ኩሉ ግዜ መንገዲታት ብጥንቃቐ ኣካፍሉ።"
    ),
    "so": (
        "Xaqiijinta aqoonsigu waxay caddeysaa uun u-qalmitaanka tijaabada mana damaanad qaaddo in "
        "ka qaybgale kasta yahay mid ammaan ah ama la aamini karo (FR-011, FR-072). Had iyo jeer waddooyinka taxaddar ku wadaag."
    ),
}
PASSWORD_RESET_ACCEPTED_I18N: dict[str, str] = {
    "en": "If an account matches those details, reset instructions have been issued.",
    "am": "ከእነዚህ ዝርዝሮች ጋር የሚዛመድ መለያ ካለ፣ የይለፍ ቃል ዳግም ማስጀመሪያ መመሪያዎች ተልከዋል።",
    "om": "Yoo herregni odeeffannoo kana wajjin walsimu jiraate, qajeelfamni jecha darbii haaromsuu ergameera.",
    "ti": "ምስዚ ዝርዝር ዝሰማማዕ ሕሳብ እንተሃልዩ፣ መምርሒ ምቕያር መሕለፊ ቃል ተላኢኹ ኣሎ።",
    "so": "Haddii xisaab ku habboon faahfaahintaas ay jirto, tilmaamaha dib-u-dejinta waa la diray.",
}
SAFETY_PLEDGE_NOTICE = SAFETY_PLEDGE_NOTICE_I18N["en"]


def get_safety_pledge_notice(lang: str = "en") -> str:
    return SAFETY_PLEDGE_NOTICE_I18N.get(lang, SAFETY_PLEDGE_NOTICE)


def get_password_reset_accepted_message(lang: str = "en") -> str:
    return PASSWORD_RESET_ACCEPTED_I18N.get(lang, PASSWORD_RESET_ACCEPTED_I18N["en"])


def issue_guest_session(preferred_lang: SupportedLang = "en") -> GuestSessionResponse:
    """Create an anonymous guest JWT without persisting any PII."""
    settings = get_settings()
    guest_id = uuid.uuid4()
    expires_delta = timedelta(days=settings.GUEST_TOKEN_EXPIRE_DAYS)
    token = create_jwt_token(
        subject=f"guest:{guest_id}",
        token_type="guest",
        claims={"role": "guest", "lang": preferred_lang},
        expires_delta=expires_delta,
    )
    return GuestSessionResponse(
        guest_id=guest_id,
        guest_token=token,
        expires_in=int(expires_delta.total_seconds()),
        preferred_lang=preferred_lang,
    )


async def _create_token_pair(
    db: AsyncSession,
    *,
    account: UserAccount,
    profile: PublicProfile,
    family_id: uuid.UUID | None = None,
) -> tuple[TokenPairResponse, RefreshToken]:
    """Mint a short-lived access JWT and a persisted rotating refresh token."""
    settings = get_settings()
    access_delta = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_jwt_token(
        subject=str(account.id),
        token_type="access",
        claims={
            "roles": account.roles,
            "profile_id": str(profile.id),
            "tv": account.token_version,
        },
        expires_delta=access_delta,
    )

    raw_refresh = generate_refresh_token()
    refresh_row = RefreshToken(
        user_id=account.id,
        token_hash=hash_token(raw_refresh),
        family_id=family_id or uuid.uuid4(),
        expires_at=datetime.now(UTC) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
    )
    db.add(refresh_row)
    await db.flush()

    response = TokenPairResponse(
        access_token=access_token,
        refresh_token=raw_refresh,
        expires_in=int(access_delta.total_seconds()),
        user_id=account.id,
        public_profile_id=profile.id,
        pseudonym_handle=profile.pseudonym_handle,
        roles=list(account.roles),
    )
    return response, refresh_row


async def _pick_unique_handle(db: AsyncSession, requested: str | None) -> str:
    if requested is not None:
        exists = (
            await db.execute(
                select(PublicProfile.id).where(PublicProfile.pseudonym_handle == requested)
            )
        ).scalar_one_or_none()
        if exists is not None:
            raise ConflictError("That pseudonym handle is already in use.")
        return requested

    for _ in range(10):
        candidate = generate_pseudonym_handle()
        exists = (
            await db.execute(
                select(PublicProfile.id).where(PublicProfile.pseudonym_handle == candidate)
            )
        ).scalar_one_or_none()
        if exists is None:
            return candidate
    raise ConflictError("Could not allocate a unique pseudonym handle; please try again.")


async def register_user(db: AsyncSession, payload: RegisterRequest) -> TokenPairResponse:
    """Create a private UserAccount paired with a separate pseudonymous PublicProfile."""
    conditions = []
    if payload.phone is not None:
        conditions.append(UserAccount.phone == payload.phone)
    if payload.email is not None:
        conditions.append(UserAccount.email == payload.email)

    if conditions:
        existing = (
            await db.execute(select(UserAccount.id).where(or_(*conditions)))
        ).scalar_one_or_none()
        if existing is not None:
            raise ConflictError("An account with that phone or email already exists.")

    handle = await _pick_unique_handle(db, payload.pseudonym_handle)

    account = UserAccount(
        phone=payload.phone,
        email=payload.email,
        password_hash=hash_password(payload.password),
        roles=["user"],
        preferred_lang=payload.preferred_lang,
    )
    db.add(account)
    await db.flush()

    profile = PublicProfile(
        user_id=account.id,
        pseudonym_handle=handle,
        avatar_seed=secrets.token_hex(8),
    )
    db.add(profile)
    await db.flush()

    tokens, _ = await _create_token_pair(db, account=account, profile=profile)
    await record_audit_event(
        db,
        actor_type="user",
        actor_id=account.id,
        actor_role="user",
        action="auth.registered",
        resource_type="user_account",
        resource_id=account.id,
        metadata_safe={
            "has_phone": account.phone is not None,
            "has_email": account.email is not None,
        },
    )
    await db.commit()
    return tokens


async def login_user(db: AsyncSession, *, identifier: str, password: str) -> TokenPairResponse:
    """Authenticate using phone (primary) or email + password."""
    cleaned = identifier.strip()
    if "@" in cleaned:
        stmt = select(UserAccount).where(UserAccount.email == cleaned.lower())
    else:
        try:
            normalized = normalize_phone(cleaned)
        except ValueError as exc:
            raise UnauthorizedError("Invalid credentials.") from exc
        stmt = select(UserAccount).where(UserAccount.phone == normalized)

    account = (await db.execute(stmt)).scalar_one_or_none()
    if (
        account is None
        or not account.is_active
        or not verify_password(password, account.password_hash)
    ):
        raise UnauthorizedError("Invalid credentials.")

    profile = (
        await db.execute(select(PublicProfile).where(PublicProfile.user_id == account.id))
    ).scalar_one()

    tokens, _ = await _create_token_pair(db, account=account, profile=profile)
    await db.commit()
    return tokens


async def rotate_refresh_token(db: AsyncSession, *, raw_refresh_token: str) -> TokenPairResponse:
    """Rotate refresh token; detect replay and revoke entire family on reuse."""
    token_digest = hash_token(raw_refresh_token)
    existing = (
        await db.execute(select(RefreshToken).where(RefreshToken.token_hash == token_digest))
    ).scalar_one_or_none()
    if existing is None:
        raise UnauthorizedError("Invalid refresh token.")

    now = datetime.now(UTC)
    if existing.revoked_at is not None:
        if existing.replaced_by_id is not None:
            # Reuse of an already-rotated token indicates possible theft; revoke the family.
            await db.execute(
                update(RefreshToken)
                .where(
                    RefreshToken.family_id == existing.family_id,
                    RefreshToken.revoked_at.is_(None),
                )
                .values(revoked_at=now)
            )
            await record_audit_event(
                db,
                actor_type="user",
                actor_id=existing.user_id,
                actor_role="user",
                action="auth.token_reuse_detected",
                resource_type="refresh_token_family",
                resource_id=existing.family_id,
            )
            await db.commit()
        raise UnauthorizedError("Refresh token has already been used or revoked.")

    if existing.expires_at <= now:
        existing.revoked_at = now
        await db.commit()
        raise UnauthorizedError("Refresh token has expired.")

    account = (
        await db.execute(select(UserAccount).where(UserAccount.id == existing.user_id))
    ).scalar_one_or_none()
    if account is None or not account.is_active:
        raise UnauthorizedError("Account is inactive.")

    profile = (
        await db.execute(select(PublicProfile).where(PublicProfile.user_id == account.id))
    ).scalar_one()

    tokens, successor = await _create_token_pair(
        db,
        account=account,
        profile=profile,
        family_id=existing.family_id,
    )
    existing.revoked_at = now
    existing.replaced_by_id = successor.id
    await db.commit()
    return tokens


async def logout_token(db: AsyncSession, *, raw_refresh_token: str) -> None:
    """Revoke a refresh token and invalidate active access tokens for that account."""
    token_digest = hash_token(raw_refresh_token)
    existing = (
        await db.execute(select(RefreshToken).where(RefreshToken.token_hash == token_digest))
    ).scalar_one_or_none()
    if existing is not None and existing.revoked_at is None:
        existing.revoked_at = datetime.now(UTC)
        await db.execute(
            update(UserAccount)
            .where(UserAccount.id == existing.user_id)
            .values(token_version=UserAccount.token_version + 1)
        )
        await db.commit()


async def quick_lock_user_sessions(db: AsyncSession, *, account: UserAccount) -> int:
    """Revoke all active refresh tokens and invalidate active access JWTs immediately."""
    now = datetime.now(UTC)
    result = await db.execute(
        update(RefreshToken)
        .where(
            RefreshToken.user_id == account.id,
            RefreshToken.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    await db.execute(
        update(UserAccount)
        .where(UserAccount.id == account.id)
        .values(token_version=UserAccount.token_version + 1)
    )
    account.token_version += 1
    await record_audit_event(
        db,
        actor_type="user",
        actor_id=account.id,
        actor_role="user",
        action="auth.quick_lock",
        resource_type="user_account",
        resource_id=account.id,
    )
    await db.commit()
    return int(result.rowcount or 0)


_DUMMY_RESET_TIMING_HASH = hash_password("DummyTimingConstantPad!2026")


async def issue_step_up_token(
    db: AsyncSession,
    *,
    account: UserAccount,
    current_password: str,
) -> tuple[str, int]:
    """Verify current password and mint a short-lived step-up JWT for sensitive actions."""
    if not verify_password(current_password, account.password_hash):
        raise UnauthorizedError("Current password is incorrect.", code="reauth_required")

    settings = get_settings()
    expires_delta = timedelta(minutes=settings.STEP_UP_TOKEN_EXPIRE_MINUTES)
    token = create_jwt_token(
        subject=str(account.id),
        token_type="step_up",
        claims={"tv": account.token_version},
        expires_delta=expires_delta,
    )
    await record_audit_event(
        db,
        actor_type="user",
        actor_id=account.id,
        actor_role="user",
        action="auth.step_up_verified",
        resource_type="user_account",
        resource_id=account.id,
    )
    await db.commit()
    return token, int(expires_delta.total_seconds())


async def request_password_reset(
    db: AsyncSession,
    *,
    identifier: str,
    notifier: NotificationAdapter,
) -> None:
    """Issue a single-use reset token via discreet notification without leaking existence."""
    cleaned = identifier.strip()
    account: UserAccount | None = None
    recipient_channel = "sms"

    if "@" in cleaned:
        recipient_channel = "email"
        account = (
            await db.execute(select(UserAccount).where(UserAccount.email == cleaned.lower()))
        ).scalar_one_or_none()
    else:
        try:
            normalized = normalize_phone(cleaned)
        except ValueError:
            normalized = ""
        if normalized:
            account = (
                await db.execute(select(UserAccount).where(UserAccount.phone == normalized))
            ).scalar_one_or_none()

    if account is None or not account.is_active:
        # Constant-time computational padding so missing vs existing identifiers look uniform.
        verify_password(cleaned or "pad", _DUMMY_RESET_TIMING_HASH)
        return

    settings = get_settings()
    now = datetime.now(UTC)
    await db.execute(
        update(PasswordResetToken)
        .where(
            PasswordResetToken.user_id == account.id,
            PasswordResetToken.used_at.is_(None),
        )
        .values(used_at=now)
    )
    raw_token = generate_refresh_token()
    db.add(
        PasswordResetToken(
            user_id=account.id,
            token_hash=hash_token(raw_token),
            expires_at=now + timedelta(minutes=settings.PASSWORD_RESET_TOKEN_EXPIRE_MINUTES),
        )
    )
    await record_audit_event(
        db,
        actor_type="user",
        actor_id=account.id,
        actor_role="user",
        action="auth.password_reset_requested",
        resource_type="user_account",
        resource_id=account.id,
        metadata_safe={},
    )
    await db.commit()

    recipient = (
        account.email
        if recipient_channel == "email" and account.email
        else (account.phone or "")
    )
    if recipient:
        reset_msg = (
            f"Adey recovery code (valid {settings.PASSWORD_RESET_TOKEN_EXPIRE_MINUTES}m): "
            f"{raw_token}"
        )
        await notifier.send(
            recipient=recipient,
            channel=recipient_channel,
            message=reset_msg,
            discreet=True,
        )


async def confirm_password_reset(
    db: AsyncSession,
    *,
    raw_token: str,
    new_password: str,
) -> None:
    """Validate single-use reset token, update Argon2id password, and revoke all sessions."""
    now = datetime.now(UTC)
    digest = hash_token(raw_token.strip())
    reset_row = (
        await db.execute(select(PasswordResetToken).where(PasswordResetToken.token_hash == digest))
    ).scalar_one_or_none()
    if reset_row is None or reset_row.used_at is not None or reset_row.expires_at <= now:
        raise UnauthorizedError("Reset token is invalid or expired.", code="invalid_reset_token")

    account = (
        await db.execute(select(UserAccount).where(UserAccount.id == reset_row.user_id))
    ).scalar_one_or_none()
    if account is None or not account.is_active:
        raise UnauthorizedError("Reset token is invalid or expired.", code="invalid_reset_token")

    account.password_hash = hash_password(new_password)
    account.token_version += 1
    reset_row.used_at = now
    await db.execute(
        update(RefreshToken)
        .where(
            RefreshToken.user_id == account.id,
            RefreshToken.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    await record_audit_event(
        db,
        actor_type="user",
        actor_id=account.id,
        actor_role="user",
        action="auth.password_reset_completed",
        resource_type="user_account",
        resource_id=account.id,
        metadata_safe={},
    )
    await db.commit()


async def accept_safety_pledge(db: AsyncSession, *, account: UserAccount) -> datetime:
    """Record explicit acknowledgement of Walking Buddy / restricted safety pledge."""
    now = datetime.now(UTC)
    account.safety_pledge_accepted_at = now
    await record_audit_event(
        db,
        actor_type="user",
        actor_id=account.id,
        actor_role="user",
        action="auth.safety_pledge_accepted",
        resource_type="user_account",
        resource_id=account.id,
    )
    await db.commit()
    return now


async def get_public_profile_view(
    db: AsyncSession,
    *,
    profile_id: uuid.UUID,
) -> PublicProfileResponse:
    """Return strictly pseudonymous public profile plus verified specialty badge if approved."""
    profile = (
        await db.execute(select(PublicProfile).where(PublicProfile.id == profile_id))
    ).scalar_one_or_none()
    if profile is None:
        raise NotFoundError("Public profile not found.")

    prof = (
        await db.execute(
            select(ProfessionalProfile).where(
                ProfessionalProfile.user_id == profile.user_id,
                ProfessionalProfile.verification_status == "approved",
            )
        )
    ).scalar_one_or_none()

    return PublicProfileResponse(
        id=profile.id,
        pseudonym_handle=profile.pseudonym_handle,
        avatar_seed=profile.avatar_seed,
        bio=profile.bio,
        verified_professional_specialty=prof.specialty if prof else None,
    )
