"""Pydantic schemas for Private Messaging and Blocking (F-10)."""

import uuid
from datetime import datetime

from pydantic import BaseModel, Field, model_validator

from app.modules.community.schemas import AuthorPublicBadge


class StartConversationRequest(BaseModel):
    target_profile_id: uuid.UUID | None = None
    organization_id: uuid.UUID | None = None
    initial_message: str | None = Field(default=None, min_length=1, max_length=4000)

    @model_validator(mode="after")
    def validate_target(self) -> "StartConversationRequest":
        if self.target_profile_id is None and self.organization_id is None:
            raise ValueError("Either target_profile_id or organization_id is required.")
        return self


class MessageResponse(BaseModel):
    id: uuid.UUID
    conversation_id: uuid.UUID
    sender_profile_id: uuid.UUID
    body: str
    created_at: datetime
    is_deleted: bool = False


class ConversationResponse(BaseModel):
    id: uuid.UUID
    conversation_type: str
    status: str
    is_initiator: bool
    peer: AuthorPublicBadge
    organization_id: uuid.UUID | None = None
    organization_name: str | None = None
    organization_type: str | None = None
    created_at: datetime
    updated_at: datetime
    initial_delivered_message: MessageResponse | None = None


class SendMessageRequest(BaseModel):
    body: str = Field(..., min_length=1, max_length=4000)
