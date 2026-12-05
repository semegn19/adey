"""Digital incident diary models (F-18, FR-180 to FR-184)."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import DateTime, ForeignKey, String, Text, Uuid
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class IncidentDiaryEntry(Base):
    """Strictly private, field-encrypted survivor incident record (FR-182)."""

    __tablename__ = "incident_diary_entries"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("user_accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    title_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    narrative_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    incident_occurred_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    location_text_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    category: Mapped[str | None] = mapped_column(String(32), nullable=True)
    person_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    relationship_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    witnesses_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    impact_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    next_steps_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    tags: Mapped[list[str]] = mapped_column(ARRAY(String(64)), nullable=False, default=list)
    content_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    edit_history_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    audio_storage_ref: Mapped[str | None] = mapped_column(String(255), nullable=True)
    audio_filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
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
