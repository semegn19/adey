"""Pydantic schemas for Professional Educational Content (F-17)."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.core.i18n import LocalizedField

MediaType = Literal["article", "blog", "video_link", "guide"]
EducationalStatus = Literal[
    "draft",
    "pending_review",
    "published",
    "needs_correction",
    "unpublished",
]


class EducationalContentResponse(BaseModel):
    id: uuid.UUID
    author_professional_id: uuid.UUID
    author_pseudonym: str
    author_specialty: str
    organization_id: uuid.UUID | None = None
    organization_name: str | None = None
    media_type: str
    title: LocalizedField
    summary: LocalizedField
    body: LocalizedField
    media_url: str | None = None
    tags: list[str]
    status: str
    published_at: datetime | None = None
    updated_at: datetime


class EducationalCreateRequest(BaseModel):
    media_type: MediaType = "article"
    title_i18n: dict[str, str] = Field(..., min_length=1)
    summary_i18n: dict[str, str] = Field(..., min_length=1)
    body_i18n: dict[str, str] = Field(..., min_length=1)
    translation_review_status: dict[str, str] = Field(default_factory=dict)
    media_url: str | None = Field(default=None, max_length=500)
    tags: list[str] = Field(default_factory=list)


class EducationalUpdateRequest(BaseModel):
    title_i18n: dict[str, str] | None = None
    summary_i18n: dict[str, str] | None = None
    body_i18n: dict[str, str] | None = None
    translation_review_status: dict[str, str] | None = None
    media_url: str | None = Field(default=None, max_length=500)
    tags: list[str] | None = None
    unpublish: bool = False


class EducationalReviewRequest(BaseModel):
    decision: Literal["approved", "needs_correction", "unpublished"]
    notes: str | None = Field(default=None, max_length=1000)
