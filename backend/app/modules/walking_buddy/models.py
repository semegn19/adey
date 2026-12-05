"""Walking Buddy route request and mutual match models (F-01, FR-070 to FR-073)."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class WalkingBuddyRequest(Base):
    """Coarse-corridor travel companion request restricted to eligible users."""

    __tablename__ = "walking_buddy_requests"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("user_accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    public_profile_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("public_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    origin_area: Mapped[str] = mapped_column(String(120), nullable=False)
    destination_area: Mapped[str] = mapped_column(String(120), nullable=False)
    origin_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    origin_lng: Mapped[float | None] = mapped_column(Float, nullable=True)
    dest_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    dest_lng: Mapped[float | None] = mapped_column(Float, nullable=True)
    departure_window_start: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    departure_window_end: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    details: Mapped[str | None] = mapped_column(String(500), nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="open", index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )


class WalkingBuddyMatch(Base):
    """Mutual opt-in walking companion pair with check-ins and optional location link."""

    __tablename__ = "walking_buddy_matches"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    request_a_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("walking_buddy_requests.id", ondelete="CASCADE"),
        nullable=False,
    )
    request_b_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("walking_buddy_requests.id", ondelete="CASCADE"),
        nullable=False,
    )
    user_a_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("user_accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_b_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("user_accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    consent_a: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    consent_b: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    location_session_a_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("location_share_sessions.id", ondelete="SET NULL"),
        nullable=True,
    )
    location_session_b_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("location_share_sessions.id", ondelete="SET NULL"),
        nullable=True,
    )
    next_check_in_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    last_check_in_a_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    last_check_in_b_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="proposed", index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )
