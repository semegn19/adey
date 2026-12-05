"""Pydantic schemas for Digital Incident Diary (F-18)."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class DiaryEntryCreateRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    narrative: str = Field(..., min_length=1, max_length=20000)
    incident_occurred_at: datetime | None = None
    location_text: str | None = Field(default=None, max_length=300)
    category: str | None = Field(default=None, max_length=32)
    person: str | None = Field(default=None, max_length=120)
    relationship: str | None = Field(default=None, max_length=120)
    witnesses: str | None = Field(default=None, max_length=300)
    impact: str | None = Field(default=None, max_length=500)
    next_steps: str | None = Field(default=None, max_length=500)
    tags: list[str] = Field(default_factory=list)


class DiaryEntryUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    narrative: str | None = Field(default=None, min_length=1, max_length=20000)
    incident_occurred_at: datetime | None = None
    location_text: str | None = Field(default=None, max_length=300)
    category: str | None = Field(default=None, max_length=32)
    person: str | None = Field(default=None, max_length=120)
    relationship: str | None = Field(default=None, max_length=120)
    witnesses: str | None = Field(default=None, max_length=300)
    impact: str | None = Field(default=None, max_length=500)
    next_steps: str | None = Field(default=None, max_length=500)
    tags: list[str] | None = None


class DiaryEntryResponse(BaseModel):
    id: uuid.UUID
    title: str
    narrative: str
    incident_occurred_at: datetime | None = None
    location_text: str | None = None
    category: str | None = None
    person: str | None = None
    relationship: str | None = None
    witnesses: str | None = None
    impact: str | None = None
    next_steps: str | None = None
    tags: list[str]
    content_sha256: str
    has_audio: bool
    audio_filename: str | None = None
    created_at: datetime
    updated_at: datetime


class DiaryExportItem(DiaryEntryResponse):
    edit_history: list[dict[str, Any]]


class DiaryExportResponse(BaseModel):
    disclaimer: str
    exported_at: datetime
    entry_count: int
    entries: list[DiaryExportItem]
