"""Pydantic schemas for Trusted Contacts (F-20)."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.modules.auth.utils import normalize_phone


class TrustedContactCreateRequest(BaseModel):
    display_name: str = Field(..., min_length=1, max_length=100)
    relationship_label: str | None = Field(default=None, max_length=64)
    contact_channel: Literal["in_app", "sms"]
    phone: str | None = Field(default=None, max_length=32)
    target_profile_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def validate_channel_target(self) -> "TrustedContactCreateRequest":
        if self.contact_channel == "sms":
            if not self.phone or not self.phone.strip():
                raise ValueError("phone is required for 'sms' trusted contacts.")
            self.phone = normalize_phone(self.phone)
        elif self.target_profile_id is None:
            raise ValueError("target_profile_id is required for 'in_app' trusted contacts.")
        return self


class TrustedContactConfirmRequest(BaseModel):
    confirmation_code: str | None = Field(default=None, min_length=4, max_length=16)


class TrustedContactResponse(BaseModel):
    id: uuid.UUID
    display_name: str
    relationship_label: str | None = None
    contact_channel: str
    status: str
    confirmed_at: datetime | None = None
    revoked_at: datetime | None = None
    created_at: datetime
    simulated_confirmation_code: str | None = None
