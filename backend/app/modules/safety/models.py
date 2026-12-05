"""SOS & Duress safety event and delivery tracking models (F-08, F-09)."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class SafetyEvent(Base):
    """SOS or Duress signal with explicit state machine (FR-105)."""

    __tablename__ = "safety_events"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("user_accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    event_type: Mapped[str] = mapped_column(String(16), nullable=False)
    trigger_method: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="created", index=True)
    region: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    location_session_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("location_share_sessions.id", ondelete="SET NULL"),
        nullable=True,
    )
    audio_storage_ref: Mapped[str | None] = mapped_column(String(255), nullable=True)
    audio_filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    audio_retention_until: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    note_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    anchor_lat_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    anchor_lng_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    nearby_broadcast_sent_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AlertDelivery(Base):
    """Per-recipient alert dispatch tracking with honest simulated labeling (FR-105, NFR-011)."""

    __tablename__ = "alert_deliveries"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    safety_event_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("safety_events.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    recipient_type: Mapped[str] = mapped_column(String(32), nullable=False)
    recipient_ref: Mapped[str] = mapped_column(String(128), nullable=False)
    recipient_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True, index=True)
    channel: Mapped[str] = mapped_column(String(32), nullable=False)
    is_simulated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    delivery_status: Mapped[str] = mapped_column(String(24), nullable=False, default="attempted")
    status_detail: Mapped[str] = mapped_column(String(255), nullable=False)
    distance_band: Mapped[str | None] = mapped_column(String(32), nullable=True)
    coarse_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    coarse_lng: Mapped[float | None] = mapped_column(Float, nullable=True)
    response_action: Mapped[str | None] = mapped_column(String(32), nullable=True)
    live_distance_agreed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    last_distance_meters: Mapped[int | None] = mapped_column(Integer, nullable=True)
    attempted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class NearbyResponderPresence(Base):
    """Time-bounded coarse responder presence for consented FR-104 nearby SOS matching."""

    __tablename__ = "nearby_responder_presences"

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("user_accounts.id", ondelete="CASCADE"),
        primary_key=True,
    )
    lat_coarse: Mapped[float] = mapped_column(Float, nullable=False)
    lng_coarse: Mapped[float] = mapped_column(Float, nullable=False)
    radius_meters: Mapped[int] = mapped_column(Integer, nullable=False, default=1000)
    is_available: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        index=True,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )
