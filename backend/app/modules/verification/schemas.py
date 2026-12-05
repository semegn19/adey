"""Pydantic schemas for professional and organization human verification."""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

VerificationStatus = Literal["pending", "in_review", "approved", "rejected", "suspended"]
OrgType = Literal[
    "one_stop_centre",
    "legal_aid",
    "health_facility",
    "shelter",
    "ngo",
    "police_unit",
    "other",
]
Specialty = Literal[
    "legal",
    "therapist",
    "all_round",
    "financial_advisor",
    "relationship_advisor",
    "children_specialist",
    "tfgbv_advisor",
    "medical",
    "psychological",
    "social_work",
    "shelter_housing",
    "other",
]


class ProfessionalApplicationRequest(BaseModel):
    specialty: Specialty
    organization_id: uuid.UUID | None = None
    display_name: str | None = Field(default=None, max_length=120)
    public_contact: str | None = Field(default=None, max_length=200)
    location_text: str | None = Field(default=None, max_length=255)
    languages: list[str] = Field(default_factory=list)
    license_number_ref: str | None = Field(default=None, max_length=128)
    bio_public: str | None = Field(default=None, max_length=1000)
    verification_contact_notes: str = Field(..., min_length=3, max_length=500)


class OrganizationApplicationRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=200)
    org_type: OrgType
    region: str = Field(..., min_length=2, max_length=100)
    zone: str | None = Field(default=None, max_length=100)
    woreda: str | None = Field(default=None, max_length=100)
    public_contact_info: dict[str, Any] = Field(default_factory=dict)
    verification_contact_notes: str = Field(..., min_length=3, max_length=500)


class EvidenceRefResponse(BaseModel):
    id: uuid.UUID
    evidence_type: str
    original_filename: str
    created_at: datetime


class VerificationApplicationResponse(BaseModel):
    id: uuid.UUID
    applicant_user_id: uuid.UUID
    target_type: Literal["professional", "organization"]
    target_id: uuid.UUID
    status: VerificationStatus
    submitted_payload: dict[str, Any]
    contact_checked: bool
    evidence_checked: bool
    decision_notes: str | None = None
    reviewed_at: datetime | None = None
    created_at: datetime
    evidence_refs: list[EvidenceRefResponse] = Field(default_factory=list)


class VerifierReviewRequest(BaseModel):
    decision: Literal["in_review", "approved", "rejected", "suspended"]
    contact_checked: bool = False
    evidence_checked: bool = False
    decision_notes: str | None = Field(default=None, max_length=1000)
