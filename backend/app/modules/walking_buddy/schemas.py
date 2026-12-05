"""Pydantic schemas for Walking Buddy (F-01)."""

import uuid
from datetime import datetime

from pydantic import BaseModel, Field, model_validator

from app.modules.community.schemas import AuthorPublicBadge


class WalkingBuddyRequestCreate(BaseModel):
    origin_area: str = Field(..., min_length=2, max_length=120)
    destination_area: str = Field(..., min_length=2, max_length=120)
    origin_lat: float | None = Field(default=None, ge=-90, le=90)
    origin_lng: float | None = Field(default=None, ge=-180, le=180)
    dest_lat: float | None = Field(default=None, ge=-90, le=90)
    dest_lng: float | None = Field(default=None, ge=-180, le=180)
    departure_window_start: datetime
    departure_window_end: datetime
    details: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def check_window(self) -> "WalkingBuddyRequestCreate":
        if self.departure_window_end <= self.departure_window_start:
            raise ValueError("departure_window_end must be after departure_window_start.")
        return self


class WalkingBuddyRequestResponse(BaseModel):
    id: uuid.UUID
    author: AuthorPublicBadge
    origin_area: str
    destination_area: str
    departure_window_start: datetime
    departure_window_end: datetime
    details: str | None = None
    status: str
    safety_disclaimer: str
    created_at: datetime


class WalkingBuddyMatchProposeRequest(BaseModel):
    my_request_id: uuid.UUID
    candidate_request_id: uuid.UUID


class WalkingBuddyAttachLocationRequest(BaseModel):
    location_session_id: uuid.UUID


class WalkingBuddyMatchResponse(BaseModel):
    id: uuid.UUID
    request_a_id: uuid.UUID
    request_b_id: uuid.UUID
    partner: AuthorPublicBadge
    is_initiator: bool = False
    my_consented: bool = False
    partner_consented: bool = False
    consent_a: bool
    consent_b: bool
    origin_area: str
    destination_area: str
    departure_window_start: datetime
    departure_window_end: datetime
    details: str | None = None
    my_location_session_id: uuid.UUID | None = None
    partner_location_session_id: uuid.UUID | None = None
    next_check_in_at: datetime | None = None
    status: str
    safety_disclaimer: str
    created_at: datetime
