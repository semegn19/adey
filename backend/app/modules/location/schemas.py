"""Pydantic schemas for Live Location Sharing (F-12)."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator

LocationPurpose = Literal["trusted_contact", "walking_buddy", "sos"]


class LocationShareCreateRequest(BaseModel):
    purpose: LocationPurpose
    duration_minutes: int = Field(default=60, ge=5, le=480)
    recipient_profile_ids: list[uuid.UUID] = Field(default_factory=list)
    recipient_contact_ids: list[uuid.UUID] = Field(default_factory=list)

    @model_validator(mode="after")
    def require_recipient(self) -> "LocationShareCreateRequest":
        if not self.recipient_profile_ids and not self.recipient_contact_ids:
            raise ValueError(
                "At least one recipient_profile_id or recipient_contact_id is required (FR-121)."
            )
        return self


class LocationPingRequest(BaseModel):
    lat: float = Field(..., ge=-90, le=90)
    lng: float = Field(..., ge=-180, le=180)


class LocationShareResponse(BaseModel):
    id: uuid.UUID
    owner_user_id: uuid.UUID
    owner_pseudonym: str | None = None
    purpose: str
    recipient_user_ids: list[uuid.UUID]
    recipient_contact_ids: list[uuid.UUID]
    status: str
    expires_at: datetime
    last_lat: float | None = None
    last_lng: float | None = None
    last_ping_at: datetime | None = None
    is_stale: bool
    stopped_at: datetime | None = None
    created_at: datetime
