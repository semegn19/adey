"""Auth, identity separation, and refresh token models (FR-001 to FR-004, FR-010)."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import Boolean, ColumnElement, DateTime, ForeignKey, Integer, String, Uuid
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.ext.hybrid import Comparator, hybrid_property
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.core.security import FieldEncryptor, blind_index


class _BlindIndexComparator(Comparator[str | None]):
    """SQL comparator translating `==` / `!=` on contact properties to blind-index queries."""

    def __eq__(self, other: object) -> ColumnElement[bool]:  # type: ignore[override]
        col = self.__clause_element__()
        if other is None:
            return col.is_(None)
        return col == blind_index(str(other))

    def __ne__(self, other: object) -> ColumnElement[bool]:  # type: ignore[override]
        col = self.__clause_element__()
        if other is None:
            return col.is_not(None)
        return col != blind_index(str(other))


class UserAccount(Base):
    """Private user account storing credentials, encrypted contact info, and roles."""

    __tablename__ = "user_accounts"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    phone_encrypted: Mapped[str | None] = mapped_column(String(512), nullable=True)
    email_encrypted: Mapped[str | None] = mapped_column(String(512), nullable=True)
    phone_hash: Mapped[str | None] = mapped_column(
        String(64), unique=True, nullable=True, index=True
    )
    email_hash: Mapped[str | None] = mapped_column(
        String(64), unique=True, nullable=True, index=True
    )
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)

    @hybrid_property
    def phone(self) -> str | None:
        if not self.phone_encrypted:
            return None
        return FieldEncryptor().decrypt_text(self.phone_encrypted)

    @phone.inplace.setter
    def _phone_setter(self, value: str | None) -> None:
        if value is None or not str(value).strip():
            self.phone_encrypted = None
            self.phone_hash = None
        else:
            cleaned = str(value).strip()
            self.phone_encrypted = FieldEncryptor().encrypt_text(cleaned)
            self.phone_hash = blind_index(cleaned)

    @phone.inplace.comparator
    @classmethod
    def _phone_comparator(cls) -> _BlindIndexComparator:
        return _BlindIndexComparator(cls.phone_hash)

    @hybrid_property
    def email(self) -> str | None:
        if not self.email_encrypted:
            return None
        return FieldEncryptor().decrypt_text(self.email_encrypted)

    @email.inplace.setter
    def _email_setter(self, value: str | None) -> None:
        if value is None or not str(value).strip():
            self.email_encrypted = None
            self.email_hash = None
        else:
            cleaned = str(value).strip().lower()
            self.email_encrypted = FieldEncryptor().encrypt_text(cleaned)
            self.email_hash = blind_index(cleaned)

    @email.inplace.comparator
    @classmethod
    def _email_comparator(cls) -> _BlindIndexComparator:
        return _BlindIndexComparator(cls.email_hash)
    roles: Mapped[list[str]] = mapped_column(
        ARRAY(String(64)),
        nullable=False,
        default=lambda: ["user"],
    )
    # Seeded dummy Fayda-verified user flag for Walking Buddy prototype (FR-010, FR-011)
    is_fayda_verified_dummy: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    fayda_dummy_ref: Mapped[str | None] = mapped_column(String(64), nullable=True)
    safety_pledge_accepted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    preferred_lang: Mapped[str] = mapped_column(String(8), nullable=False, default="en")
    camouflage_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    token_version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default="1",
    )
    strike_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    moderation_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="good_standing",
    )
    suspended_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    duress_pin_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )

    public_profile: Mapped["PublicProfile"] = relationship(
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan",
    )


class PublicProfile(Base):
    """Pseudonymous public profile separated from private account data (FR-003, FR-004)."""

    __tablename__ = "public_profiles"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("user_accounts.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    pseudonym_handle: Mapped[str] = mapped_column(
        String(32),
        unique=True,
        nullable=False,
        index=True,
    )
    avatar_seed: Mapped[str] = mapped_column(String(64), nullable=False)
    bio: Mapped[str | None] = mapped_column(String(280), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )

    user: Mapped[UserAccount] = relationship(back_populates="public_profile")


class RefreshToken(Base):
    """Rotating refresh token record supporting family revocation and quick-lock."""

    __tablename__ = "refresh_tokens"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("user_accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    family_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    replaced_by_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )


class PasswordResetToken(Base):
    """Single-use, time-limited token hash for non-enumerating password recovery."""

    __tablename__ = "password_reset_tokens"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("user_accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )
