"""Live location sharing session model (F-12, FR-120 to FR-125)."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import DateTime, ForeignKey, String, Uuid
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.ext.hybrid import hybrid_property
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.security import FieldEncryptor


class LocationShareSession(Base):
    """Explicit, recipient-scoped, time-bounded live location session."""

    __tablename__ = "location_share_sessions"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("user_accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    purpose: Mapped[str] = mapped_column(String(32), nullable=False)
    recipient_user_ids: Mapped[list[uuid.UUID]] = mapped_column(
        ARRAY(Uuid),
        nullable=False,
        default=list,
    )
    recipient_contact_ids: Mapped[list[uuid.UUID]] = mapped_column(
        ARRAY(Uuid),
        nullable=False,
        default=list,
    )
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="active", index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_lat_encrypted: Mapped[str | None] = mapped_column(String(512), nullable=True)
    last_lng_encrypted: Mapped[str | None] = mapped_column(String(512), nullable=True)

    @hybrid_property
    def last_lat(self) -> float | None:
        if not self.last_lat_encrypted:
            return None
        return float(FieldEncryptor().decrypt_text(self.last_lat_encrypted))

    @last_lat.inplace.setter
    def _last_lat_setter(self, value: float | None) -> None:
        self.last_lat_encrypted = (
            FieldEncryptor().encrypt_text(str(float(value))) if value is not None else None
        )

    @hybrid_property
    def last_lng(self) -> float | None:
        if not self.last_lng_encrypted:
            return None
        return float(FieldEncryptor().decrypt_text(self.last_lng_encrypted))

    @last_lng.inplace.setter
    def _last_lng_setter(self, value: float | None) -> None:
        self.last_lng_encrypted = (
            FieldEncryptor().encrypt_text(str(float(value))) if value is not None else None
        )
    last_ping_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    stopped_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )
