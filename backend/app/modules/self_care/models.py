"""Self-care feed and relationship self-assessment models (F-16, F-19)."""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Boolean, DateTime, Index, Integer, String, Text, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class SelfCareItem(Base):
    """Supportive, non-distressing self-care home feed item (FR-190, FR-191)."""

    __tablename__ = "self_care_items"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    item_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    title_i18n: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    content_i18n: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    translation_review_status: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
    )
    duration_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    display_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_published: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )


class SelfAssessmentTemplate(Base):
    """Informational relationship self-reflection checklist template (FR-160, FR-161)."""

    __tablename__ = "self_assessment_templates"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    version: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    title_i18n: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    disclaimer_i18n: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    questions: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False)
    guidance_bands: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )


class SelfAssessmentRecord(Base):
    """Optional consent-gated saved self-assessment reflection (FR-162)."""

    __tablename__ = "self_assessment_records"
    __table_args__ = (
        Index("ix_self_assessment_subject", "subject_type", "subject_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    subject_type: Mapped[str] = mapped_column(String(16), nullable=False)
    subject_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    template_version: Mapped[str] = mapped_column(String(32), nullable=False)
    responses_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    reflection_band: Mapped[str] = mapped_column(String(32), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )


class MoodCheckIn(Base):
    """Per-actor mood check-in recorded from Home / Self-Care (Phase 2 extension)."""

    __tablename__ = "mood_checkins"
    __table_args__ = (
        Index("ix_mood_checkins_subject_created", "subject_type", "subject_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    subject_type: Mapped[str] = mapped_column(String(16), nullable=False)
    subject_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    mood: Mapped[str] = mapped_column(String(32), nullable=False)
    note_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )
