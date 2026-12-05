"""Pydantic schemas for Self-Care Feed (F-19) and Relationship Self-Assessment (F-16)."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.core.i18n import LocalizedField

SelfCareType = Literal["breathing", "grounding", "affirmation", "wellness_guide"]


class SelfCareItemResponse(BaseModel):
    id: uuid.UUID
    item_type: str
    title: LocalizedField
    content: LocalizedField
    duration_minutes: int | None = None
    display_order: int


class SelfCareCreateRequest(BaseModel):
    item_type: SelfCareType
    title_i18n: dict[str, str] = Field(..., min_length=1)
    content_i18n: dict[str, str] = Field(..., min_length=1)
    translation_review_status: dict[str, str] = Field(default_factory=dict)
    duration_minutes: int | None = Field(default=None, ge=1, le=120)
    display_order: int = 0
    is_published: bool = True


class AssessmentQuestionView(BaseModel):
    id: str
    category: str
    domain: str = "general"
    domain_label: LocalizedField | None = None
    prompt: LocalizedField
    help_text: LocalizedField | None = None
    quick_checkin: bool = False
    reverse_scored: bool = False


class SelfAssessmentTemplateResponse(BaseModel):
    version: str
    title: LocalizedField
    disclaimer: LocalizedField
    questions: list[AssessmentQuestionView]


AssessmentFrequency = Literal["never", "sometimes", "often", "skipped"]


class AssessmentAnswerItem(BaseModel):
    question_id: str
    frequency: AssessmentFrequency


class SelfAssessmentEvaluateRequest(BaseModel):
    answers: list[AssessmentAnswerItem] = Field(..., min_length=1)
    save: bool = False
    context_relation: Literal["partner", "family", "other", "unspecified"] = "unspecified"


class AssessmentRecommendation(BaseModel):
    key: str
    page: str
    title: LocalizedField
    description: LocalizedField


class SelfAssessmentEvaluateResponse(BaseModel):
    template_version: str
    disclaimer: LocalizedField
    reflection_band: str
    guidance: LocalizedField
    support_note: str
    flagged_domains: list[str] = Field(default_factory=list)
    critical_trigger: bool = False
    has_support_network: bool | None = None
    recommendations: list[AssessmentRecommendation] = Field(default_factory=list)
    saved: bool
    saved_record_id: uuid.UUID | None = None


class SavedAssessmentResponse(BaseModel):
    id: uuid.UUID
    template_version: str
    reflection_band: str
    flagged_domains: list[str] = Field(default_factory=list)
    answers: list[dict[str, str]]
    created_at: datetime


MoodValue = Literal["radiant", "good", "okay", "low", "heavy"]


class MoodCheckInRequest(BaseModel):
    mood: MoodValue
    note: str | None = Field(default=None, max_length=500)


class MoodCheckInResponse(BaseModel):
    id: uuid.UUID
    mood: MoodValue
    note: str | None = None
    created_at: datetime


class MoodHistoryResponse(BaseModel):
    latest: MoodCheckInResponse | None = None
    history: list[MoodCheckInResponse] = Field(default_factory=list)
