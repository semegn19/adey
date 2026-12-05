"""Schemas for automated data retention & hard-deletion sweeps (NFR-014)."""

from datetime import datetime

from pydantic import BaseModel


class RetentionSweepResponse(BaseModel):
    """Counts of records and encrypted objects purged during a retention sweep."""

    ran_at: datetime
    expired_location_sessions_marked: int = 0
    purged_location_sessions: int = 0
    purged_refresh_tokens: int = 0
    purged_verification_evidence: int = 0
    purged_safety_audio: int = 0
    purged_withdrawn_consents: int = 0
    purged_nearby_presences: int = 0
    purged_rag_conversations: int = 0
    storage_delete_errors: int = 0
