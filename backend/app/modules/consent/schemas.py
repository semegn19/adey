"""Pydantic schemas for consent endpoints."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class ConsentPurposeResponse(BaseModel):
    purpose: str
    title: str
    description: str
    policy_version: str
    retention_on_withdrawal: str


class ConsentStatusResponse(BaseModel):
    purpose: str
    title: str
    description: str
    policy_version: str
    granted: bool
    granted_at: datetime | None = None
    withdrawn_at: datetime | None = None


class ConsentGrantRequest(BaseModel):
    purpose: str = Field(..., min_length=2, max_length=64)
    policy_version: str = Field(..., min_length=2, max_length=32)


class ConsentWithdrawResponse(BaseModel):
    purpose: str
    granted: Literal[False] = False
    withdrawn_at: datetime
    retention_explanation: str
