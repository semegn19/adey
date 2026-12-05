"""Pydantic schemas for auth, guest sessions, and private/public profiles."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

from app.modules.auth.utils import normalize_phone

SupportedLang = Literal["en", "am", "om", "ti", "so"]


class GuestSessionRequest(BaseModel):
    preferred_lang: SupportedLang = "en"


class GuestSessionResponse(BaseModel):
    guest_id: uuid.UUID
    guest_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
    preferred_lang: SupportedLang


class RegisterRequest(BaseModel):
    phone: str | None = Field(default=None, max_length=32)
    email: EmailStr | None = None
    password: str = Field(..., min_length=8, max_length=128)
    pseudonym_handle: str | None = Field(default=None, min_length=3, max_length=32)
    preferred_lang: SupportedLang = "en"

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
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned.replace("_", "").replace("-", "").isalnum():
            raise ValueError("Pseudonym may only contain letters, numbers, '_' and '-'.")
        return cleaned

    @model_validator(mode="after")
    def require_phone_or_email(self) -> "RegisterRequest":
        if self.phone is None and self.email is None:
            raise ValueError("Phone number (primary) or email is required to register.")
        return self


class LoginRequest(BaseModel):
    identifier: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=1, max_length=128)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(..., min_length=16, max_length=512)


class LogoutRequest(BaseModel):
    refresh_token: str = Field(..., min_length=16, max_length=512)


class DeleteAccountRequest(BaseModel):
    current_password: str | None = Field(default=None, min_length=1, max_length=128)


class StepUpRequest(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=128)


class StepUpResponse(BaseModel):
    step_up_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int


class PasswordResetRequest(BaseModel):
    identifier: str = Field(..., min_length=3, max_length=255)


class PasswordResetAcceptedResponse(BaseModel):
    status: Literal["accepted"] = "accepted"
    message: str


class PasswordResetConfirmRequest(BaseModel):
    token: str = Field(..., min_length=16, max_length=512)
    new_password: str = Field(..., min_length=8, max_length=128)


class PasswordResetConfirmResponse(BaseModel):
    status: Literal["password_updated"] = "password_updated"


class TokenPairResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
    user_id: uuid.UUID
    public_profile_id: uuid.UUID
    pseudonym_handle: str
    roles: list[str]


class PrivateAccountResponse(BaseModel):
    id: uuid.UUID
    phone: str | None
    email: str | None
    roles: list[str]
    is_fayda_verified_dummy: bool
    safety_pledge_accepted_at: datetime | None
    preferred_lang: str
    camouflage_enabled: bool
    has_duress_pin: bool = False
    created_at: datetime


class UpdatePrivateAccountRequest(BaseModel):
    preferred_lang: SupportedLang | None = None
    camouflage_enabled: bool | None = None


class PublicProfileResponse(BaseModel):
    """Strictly pseudonymous public view (FR-004: zero private contact fields)."""

    id: uuid.UUID
    pseudonym_handle: str
    avatar_seed: str
    bio: str | None = None
    verified_professional_specialty: str | None = None


class UpdatePublicProfileRequest(BaseModel):
    pseudonym_handle: str | None = Field(default=None, min_length=3, max_length=32)
    avatar_seed: str | None = Field(default=None, min_length=2, max_length=64)
    bio: str | None = Field(default=None, max_length=280)

    @field_validator("pseudonym_handle")
    @classmethod
    def validate_handle(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned.replace("_", "").replace("-", "").isalnum():
            raise ValueError("Pseudonym may only contain letters, numbers, '_' and '-'.")
        return cleaned


class SafetyPledgeResponse(BaseModel):
    accepted_at: datetime
    notice: str
