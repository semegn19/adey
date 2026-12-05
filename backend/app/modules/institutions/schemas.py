"""Pydantic schemas for Institutional Dashboards (F-22) and Private Service Reviews (F-24)."""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

from app.modules.auth.utils import normalize_phone
from app.modules.verification.schemas import OrgType, Specialty

AssistanceStatus = Literal["submitted", "acknowledged", "in_progress", "closed"]


class InstitutionSummaryResponse(BaseModel):
    organization_id: uuid.UUID
    name: str
    org_type: str
    region: str | None = None
    org_role: str
    allows_assistance_requests: bool


class InstitutionAssistanceRequestView(BaseModel):
    id: uuid.UUID
    service_listing_id: uuid.UUID | None = None
    help_category: str | None = None
    requester_type: str
    contact_info: str | None = None
    note: str | None = None
    status: str
    created_at: datetime
    updated_at: datetime


class UpdateAssistanceStatusRequest(BaseModel):
    status: AssistanceStatus


class UpdateOrgListingRequest(BaseModel):
    operating_hours: str | None = Field(default=None, max_length=200)
    accepts_referrals: bool | None = None


class PrivateReviewCreateRequest(BaseModel):
    service_listing_id: uuid.UUID | None = None
    service_quality_score: int = Field(..., ge=1, le=5)
    accessibility_score: int = Field(..., ge=1, le=5)
    missing_services: list[str] = Field(default_factory=list)
    accessibility_issues: list[str] = Field(default_factory=list)
    comment: str | None = Field(default=None, max_length=1500)
    escalate_to_admin: bool = False


class PrivateReviewResponse(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    service_listing_id: uuid.UUID | None = None
    service_quality_score: int
    accessibility_score: int
    missing_services: list[str]
    accessibility_issues: list[str]
    comment_sanitized: str | None = None
    escalated_to_admin: bool
    institution_response: str | None = None
    responded_at: datetime | None = None
    created_at: datetime
    privacy_warning: str | None = None


class InstitutionReviewReplyRequest(BaseModel):
    institution_response: str = Field(..., min_length=2, max_length=1500)


class UpdateOrganizationProfileRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    org_type: OrgType | None = None
    region: str | None = Field(default=None, min_length=2, max_length=100)
    zone: str | None = Field(default=None, max_length=100)
    woreda: str | None = Field(default=None, max_length=100)
    description_en: str | None = Field(default=None, max_length=2000)
    services_offered: list[str] | None = None
    accessibility_tags: list[str] | None = None
    public_contact_info: dict[str, Any] | None = None
    allows_assistance_requests: bool | None = None


class InstitutionProfessionalCreateRequest(BaseModel):
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=32)
    password: str = Field(..., min_length=8, max_length=128)
    display_name: str = Field(..., min_length=2, max_length=120)
    pseudonym_handle: str | None = Field(default=None, min_length=3, max_length=32)
    specialty: Specialty
    license_number_ref: str | None = Field(default=None, max_length=128)
    public_contact: str | None = Field(default=None, max_length=200)
    location_text: str | None = Field(default=None, max_length=255)
    languages: list[str] = Field(default_factory=list)
    bio_public: str | None = Field(default=None, max_length=1000)

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        return normalize_phone(value)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: EmailStr | None) -> str | None:
        if value is None:
            return None
        return str(value).strip().lower()

    @field_validator("pseudonym_handle")
    @classmethod
    def validate_handle(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        cleaned = value.strip()
        if not cleaned.replace("_", "").replace("-", "").isalnum():
            raise ValueError("Pseudonym may only contain letters, numbers, '_' and '-'.")
        return cleaned

    @model_validator(mode="after")
    def require_email_or_phone(self) -> "InstitutionProfessionalCreateRequest":
        if self.phone is None and self.email is None:
            raise ValueError("Email or phone number is required to register a professional.")
        return self


class InstitutionProfessionalResponse(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    public_profile_id: uuid.UUID
    pseudonym_handle: str
    email: str | None = None
    phone: str | None = None
    display_name: str
    specialty: str
    public_contact: str | None = None
    location_text: str | None = None
    languages: list[str] = Field(default_factory=list)
    license_number_ref: str | None = None
    bio_public: str | None = None
    organization_id: uuid.UUID | None = None
    organization_name: str | None = None
    verification_status: str
    verified_at: datetime | None = None
    created_at: datetime


class UpdateProfessionalSelfProfileRequest(BaseModel):
    display_name: str | None = Field(default=None, min_length=2, max_length=120)
    pseudonym_handle: str | None = Field(default=None, min_length=3, max_length=32)
    specialty: Specialty | None = None
    public_contact: str | None = Field(default=None, max_length=200)
    location_text: str | None = Field(default=None, max_length=255)
    languages: list[str] | None = None
    license_number_ref: str | None = Field(default=None, max_length=128)
    bio_public: str | None = Field(default=None, max_length=1000)

    @field_validator("pseudonym_handle")
    @classmethod
    def validate_handle(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        cleaned = value.strip()
        if not cleaned.replace("_", "").replace("-", "").isalnum():
            raise ValueError("Pseudonym may only contain letters, numbers, '_' and '-'.")
        return cleaned

