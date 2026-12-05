"""Pydantic schemas for Support Directory, Map, and Assistance Requests (F-03)."""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.core.i18n import LocalizedField

ListingCategory = Literal[
    "one_stop_centre",
    "police",
    "legal",
    "health",
    "shelter",
    "helpline",
    "psychosocial",
    "social",
    "humanitarian",
    "economic",
]
VerificationStatus = Literal["pending", "approved", "rejected", "suspended"]
CoordinatePrecision = Literal["exact_facility", "approximate_city_center", "none"]
HelpCategory = Literal[
    "physical_violence",
    "sexual_violence",
    "emotional_abuse",
    "economic_abuse",
    "digital_tfgbv",
    "harmful_practices",
    "legal_aid",
    "medical_support",
    "safe_shelter",
    "psychosocial",
    "other",
]


class PhoneEntry(BaseModel):
    label: str = Field(..., min_length=1, max_length=64)
    number: str = Field(..., min_length=3, max_length=32)


class ServiceListingResponse(BaseModel):
    id: uuid.UUID
    external_ref: str | None = None
    organization_id: uuid.UUID | None
    name: LocalizedField
    category: str
    region: str
    zone: str | None = None
    woreda: str | None = None
    city: str | None = None
    address_text: str | None = None
    lat: float | None = None
    lng: float | None = None
    coordinate_precision: str = "none"
    distance_km: float | None = None
    services_summary: str | None = None
    website: str | None = None
    confidence: str | None = None
    phone_numbers: list[dict[str, Any]]
    operating_hours: str | None = None
    accepts_referrals: bool
    availability_verified: bool
    accessibility_tags: list[str]
    verification_status: str
    source_provenance: str
    last_checked_at: datetime | None = None


class ServiceListingSubmitRequest(BaseModel):
    organization_id: uuid.UUID | None = None
    name_i18n: dict[str, str] = Field(..., min_length=1)
    category: ListingCategory
    region: str = Field(..., min_length=2, max_length=100)
    zone: str | None = Field(default=None, max_length=100)
    woreda: str | None = Field(default=None, max_length=100)
    address_text: str | None = Field(default=None, max_length=300)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
    phone_numbers: list[PhoneEntry] = Field(default_factory=list)
    operating_hours: str | None = Field(default=None, max_length=200)
    accessibility_tags: list[str] = Field(default_factory=list)
    source_provenance: str = Field(..., min_length=3, max_length=255)


class VerifierListingReviewRequest(BaseModel):
    verification_status: VerificationStatus
    accepts_referrals: bool = False
    availability_verified: bool = False


class PublicOrganizationResponse(BaseModel):
    id: uuid.UUID
    name: str
    org_type: str
    region: str | None = None
    zone: str | None = None
    woreda: str | None = None
    description: LocalizedField
    services_offered: list[str]
    accessibility_tags: list[str]
    public_contact_info: dict[str, Any]
    allows_assistance_requests: bool
    verification_status: str
    verified_at: datetime | None = None


class AssistanceRequestCreate(BaseModel):
    service_listing_id: uuid.UUID | None = None
    help_category: HelpCategory | None = None
    contact_info: str | None = Field(default=None, max_length=255)
    note: str | None = Field(default=None, max_length=1500)


class AssistanceRequestResponse(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    service_listing_id: uuid.UUID | None = None
    help_category: str | None = None
    requester_type: str
    status: str
    created_at: datetime


class AssistanceRequestSummaryResponse(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    organization_name: str
    service_listing_id: uuid.UUID | None = None
    help_category: str | None = None
    status: str
    created_at: datetime
    updated_at: datetime


class PublicProfessionalResponse(BaseModel):
    id: uuid.UUID
    profile_id: uuid.UUID
    pseudonym_handle: str
    display_name: str
    avatar_seed: str
    photo_url: str | None = None
    specialty: str
    bio_public: str | None = None
    public_contact: str | None = None
    location_text: str | None = None
    languages: list[str] = Field(default_factory=list)
    organization_id: uuid.UUID | None = None
    organization_name: str | None = None
    verified_at: datetime | None = None
