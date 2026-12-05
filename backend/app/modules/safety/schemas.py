"""Pydantic schemas for SOS & Duress Signals (F-08, F-09)."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

TriggerMethod = Literal["button", "voice", "shake"]
NearbyRespondAction = Literal["checking_safely", "calling_helpline", "declined"]


class DuressPinRequest(BaseModel):
    duress_pin: str = Field(..., min_length=4, max_length=12, pattern=r"^\d+$")
    current_password: str = Field(..., min_length=1, max_length=128)
    current_duress_pin: str | None = Field(
        default=None, min_length=4, max_length=12, pattern=r"^\d+$"
    )


class SafetyTriggerRequest(BaseModel):
    trigger_method: TriggerMethod = "button"
    location_session_id: uuid.UUID | None = None
    note: str | None = Field(default=None, max_length=500)
    notify_nearby_users: bool | None = None
    nearby_radius_meters: int | None = Field(default=None, ge=200, le=3000)
    lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    lng: float | None = Field(default=None, ge=-180.0, le=180.0)
    region: str | None = Field(default=None, max_length=100)


class NearbyPresenceUpdateRequest(BaseModel):
    is_available: bool = True
    lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    lng: float | None = Field(default=None, ge=-180.0, le=180.0)
    radius_meters: int = Field(default=1000, ge=200, le=3000)
    duration_minutes: int = Field(default=30, ge=5, le=30)


class NearbyPresenceResponse(BaseModel):
    is_available: bool
    lat_coarse: float | None = None
    lng_coarse: float | None = None
    radius_meters: int | None = None
    expires_at: datetime | None = None
    eligibility_notice: str
    safety_expectation_notice: str


class NearbyAlertRespondRequest(BaseModel):
    action: NearbyRespondAction
    agree_live_distance: bool = False


class NearbyLiveDistanceUpdateRequest(BaseModel):
    lat: float = Field(..., ge=-90.0, le=90.0)
    lng: float = Field(..., ge=-180.0, le=180.0)


class NearbyLiveDistanceResponse(BaseModel):
    delivery_id: uuid.UUID
    safety_event_id: uuid.UUID
    current_distance_meters: int
    distance_band: str
    trend: Literal["closer", "farther", "steady"]
    updated_at: datetime
    safety_expectation_notice: str


class NearbyAlertReportRequest(BaseModel):
    reason: str = Field(..., min_length=3, max_length=64)
    details: str | None = Field(default=None, max_length=1000)
    block_sender: bool = True


class NearbyAlertResponse(BaseModel):
    delivery_id: uuid.UUID
    safety_event_id: uuid.UUID
    event_status: str
    delivery_status: str
    response_action: str | None = None
    live_distance_agreed: bool
    current_distance_meters: int | None = None
    distance_band: str
    coarse_lat: float
    coarse_lng: float
    sender_handle: str | None = None
    attempted_at: datetime
    acknowledged_at: datetime | None = None
    camouflaged_notice: str = "Your period might come today. Don't forget your pads!"
    safety_expectation_notice: str
    platform_limitation_notice: str


class SafetyCancelRequest(BaseModel):
    duress_pin: str | None = Field(default=None, min_length=4, max_length=12)


class AlertDeliveryResponse(BaseModel):
    id: uuid.UUID
    recipient_type: str
    recipient_ref: str
    channel: str
    is_simulated: bool
    delivery_status: str
    status_detail: str
    distance_band: str | None = None
    last_distance_meters: int | None = None
    attempted_at: datetime
    acknowledged_at: datetime | None = None


class SafetyEventResponse(BaseModel):
    id: uuid.UUID
    event_type: str
    trigger_method: str
    status: str
    location_session_id: uuid.UUID | None = None
    has_audio: bool
    audio_filename: str | None = None
    honest_status_notice: str
    platform_limitation_notice: str
    created_at: datetime
    cancelled_at: datetime | None = None
    resolved_at: datetime | None = None
    deliveries: list[AlertDeliveryResponse] = Field(default_factory=list)


class IncomingTrustedAlertResponse(BaseModel):
    delivery_id: uuid.UUID
    safety_event_id: uuid.UUID
    event_type: str
    event_status: str
    delivery_status: str
    sender_handle: str
    location_session_id: uuid.UUID | None = None
    attempted_at: datetime
    acknowledged_at: datetime | None = None
