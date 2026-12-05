"""Pydantic schemas for Group Discussions & Video Sessions (F-13)."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, HttpUrl

from app.core.i18n import LocalizedField

EligibilityPolicy = Literal["open_registered", "approval_required", "invite_only"]


class GroupSessionCreateRequest(BaseModel):
    title_i18n: dict[str, str] = Field(..., min_length=1)
    description_i18n: dict[str, str] = Field(default_factory=dict)
    scheduled_at: datetime
    duration_mins: int = Field(default=60, ge=15, le=240)
    meeting_url: HttpUrl
    eligibility_policy: EligibilityPolicy = "open_registered"
    max_participants: int = Field(default=20, ge=2, le=200)


class GroupSessionSummaryResponse(BaseModel):
    """Public/browse view intentionally omitting meeting_url (FR-132)."""

    id: uuid.UUID
    host_professional_id: uuid.UUID
    host_pseudonym: str
    organization_id: uuid.UUID | None = None
    title: LocalizedField
    description: LocalizedField
    scheduled_at: datetime
    duration_mins: int
    eligibility_policy: str
    max_participants: int
    status: str
    my_participation_status: str | None = None


class GroupSessionDetailResponse(GroupSessionSummaryResponse):
    """Detailed view including decrypted meeting_url ONLY for host or eligible invitees."""

    meeting_url: str | None = None


class ParticipantManageRequest(BaseModel):
    action: Literal["invite", "approve", "remove"]
