"""Pydantic schemas for Resource Library and human review (F-06)."""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.core.i18n import LocalizedField

ResourceCategory = Literal[
    "emergency_contact",
    "legal",
    "health",
    "emotional",
    "social",
    "financial",
    "other",
]
ResourceStatus = Literal["draft", "pending_review", "published", "needs_correction", "withdrawn"]
SourceType = Literal["curated", "researched", "scraped"]


class ResourceResponse(BaseModel):
    id: uuid.UUID
    external_ref: str | None = None
    category: str
    title: LocalizedField
    summary: LocalizedField
    body: LocalizedField
    contacts: list[dict[str, Any]]
    external_links: list[dict[str, Any]] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    source_provenance: str
    source_type: str
    status: str
    last_verified_at: datetime | None = None
    updated_at: datetime


class ResourceCreateRequest(BaseModel):
    category: ResourceCategory
    title_i18n: dict[str, str] = Field(..., min_length=1)
    summary_i18n: dict[str, str] = Field(..., min_length=1)
    body_i18n: dict[str, str] = Field(..., min_length=1)
    translation_review_status: dict[str, str] = Field(default_factory=dict)
    contacts: list[dict[str, Any]] = Field(default_factory=list)
    external_links: list[dict[str, Any]] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    source_provenance: str = Field(..., min_length=3, max_length=255)
    source_type: SourceType = "researched"


class ResourceUpdateRequest(BaseModel):
    category: ResourceCategory | None = None
    title_i18n: dict[str, str] | None = None
    summary_i18n: dict[str, str] | None = None
    body_i18n: dict[str, str] | None = None
    translation_review_status: dict[str, str] | None = None
    contacts: list[dict[str, Any]] | None = None
    source_provenance: str | None = Field(default=None, min_length=3, max_length=255)


class ResourceReviewRequest(BaseModel):
    decision: Literal["approved", "needs_correction", "withdrawn"]
    notes: str | None = Field(default=None, max_length=1000)


class ResourceReviewHistoryItem(BaseModel):
    id: uuid.UUID
    decision: str
    notes: str | None = None
    reviewed_at: datetime


class ResourceBookmarkResponse(BaseModel):
    resource_id: uuid.UUID
    bookmarked: bool
