"""Pydantic schemas for Circles, Forum Discussions, Reporting, and Moderation."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.core.i18n import LocalizedField

MembershipPolicy = Literal["open", "approval", "invite"]
DigestMode = Literal["instant", "daily", "muted"]
ReportTargetType = Literal["post", "comment", "educational", "message", "circle"]
ReportReason = Literal[
    "harassment",
    "doxxing_pii",
    "harmful_advice",
    "self_harm_crisis",
    "spam",
    "other",
]
ModerationResolution = Literal["dismissed", "hidden", "removed"]


class CircleResponse(BaseModel):
    id: uuid.UUID
    slug: str
    name: LocalizedField
    description: LocalizedField
    membership_policy: str
    is_public_readable: bool
    has_assigned_moderator: bool
    is_member: bool = False
    notifications_enabled: bool | None = None
    digest_mode: str | None = None


class CircleCreateRequest(BaseModel):
    slug: str = Field(..., min_length=2, max_length=64, pattern=r"^[a-z0-9\-]+$")
    name_i18n: dict[str, str] = Field(..., min_length=1)
    description_i18n: dict[str, str] = Field(default_factory=dict)
    membership_policy: MembershipPolicy = "open"
    is_public_readable: bool = True
    has_assigned_moderator: bool = False


class CircleNotificationsUpdate(BaseModel):
    notifications_enabled: bool
    digest_mode: DigestMode = "instant"


class CircleMembershipResponse(BaseModel):
    circle_id: uuid.UUID
    status: str
    notifications_enabled: bool
    digest_mode: str
    joined_at: datetime


class AuthorPublicBadge(BaseModel):
    """Pseudonymous author view (FR-004, FR-050, FR-052); verified pros expose clinic details."""

    profile_id: uuid.UUID
    pseudonym_handle: str
    avatar_seed: str
    verified_professional_specialty: str | None = None
    display_name: str | None = None
    photo_url: str | None = None
    public_contact: str | None = None
    location_text: str | None = None


class ForumPostCreateRequest(BaseModel):
    title: str = Field(..., min_length=3, max_length=200)
    body: str = Field(..., min_length=3, max_length=10000)


class ForumPostResponse(BaseModel):
    id: uuid.UUID
    circle_id: uuid.UUID
    author: AuthorPublicBadge
    title: str
    body: str
    visibility_status: str
    like_count: int = 0
    liked_by_me: bool = False
    saved_by_me: bool = False
    comment_count: int = 0
    created_at: datetime
    updated_at: datetime


class ForumPostLikeResponse(BaseModel):
    post_id: uuid.UUID
    liked: bool
    like_count: int


class ForumPostSaveResponse(BaseModel):
    post_id: uuid.UUID
    saved: bool


class ForumCommentCreateRequest(BaseModel):
    body: str = Field(..., min_length=1, max_length=5000)
    parent_comment_id: uuid.UUID | None = None


class ForumCommentResponse(BaseModel):
    id: uuid.UUID
    post_id: uuid.UUID
    parent_comment_id: uuid.UUID | None = None
    author: AuthorPublicBadge
    body: str
    visibility_status: str
    created_at: datetime


class ContentReportCreate(BaseModel):
    target_type: ReportTargetType
    target_id: uuid.UUID
    reason: ReportReason
    details: str | None = Field(default=None, max_length=1000)


class ContentReportResponse(BaseModel):
    id: uuid.UUID
    target_type: str
    target_id: uuid.UUID
    reason: str
    details: str | None = None
    created_at: datetime


class ModerationFlagView(BaseModel):
    id: uuid.UUID
    source: str
    is_advisory: bool
    risk_level: str
    reason: str
    created_at: datetime


class ModerationCaseResponse(BaseModel):
    id: uuid.UUID
    target_type: str
    target_id: uuid.UUID
    status: str
    priority: str
    resolution: str | None = None
    resolution_notes: str | None = None
    resolved_at: datetime | None = None
    created_at: datetime
    reports: list[ContentReportResponse] = Field(default_factory=list)
    advisory_flags: list[ModerationFlagView] = Field(default_factory=list)


class ModerationResolveRequest(BaseModel):
    resolution: ModerationResolution
    apply_strike: bool = False
    resolution_notes: str | None = Field(default=None, max_length=1000)
