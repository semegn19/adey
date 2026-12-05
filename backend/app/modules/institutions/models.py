"""Private institutional service review models (F-24, FR-240 to FR-244)."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, Uuid
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class InstitutionalReview(Base):
    """Anonymous, non-public feedback sent privately to an institution (FR-241, FR-242)."""

    __tablename__ = "institutional_reviews"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    service_listing_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("service_listings.id", ondelete="SET NULL"),
        nullable=True,
    )
    service_quality_score: Mapped[int] = mapped_column(Integer, nullable=False)
    accessibility_score: Mapped[int] = mapped_column(Integer, nullable=False)
    missing_services: Mapped[list[str]] = mapped_column(
        ARRAY(String(64)),
        nullable=False,
        default=list,
    )
    accessibility_issues: Mapped[list[str]] = mapped_column(
        ARRAY(String(64)),
        nullable=False,
        default=list,
    )
    comment_sanitized: Mapped[str | None] = mapped_column(Text, nullable=True)
    escalated_to_admin: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    institution_response: Mapped[str | None] = mapped_column(Text, nullable=True)
    responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )
