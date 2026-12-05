"""Consent management API endpoints (FR-150 to FR-156)."""

from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import ActorContext, get_current_actor
from app.core.i18n import pick_language
from app.modules.consent.catalogue import CONSENT_CATALOGUE
from app.modules.consent.schemas import (
    ConsentGrantRequest,
    ConsentPurposeResponse,
    ConsentStatusResponse,
    ConsentWithdrawResponse,
)
from app.modules.consent.service import (
    grant_consent,
    list_consent_statuses,
    withdraw_consent,
)

router = APIRouter(prefix="/consents", tags=["consent"])


@router.get("/catalogue", response_model=list[ConsentPurposeResponse])
async def get_consent_catalogue(
    lang: str | None = Query(default=None),
    accept_language: Annotated[str | None, Header(alias="Accept-Language")] = None,
) -> list[ConsentPurposeResponse]:
    """Return all unbundled consent purposes and plain-language explanations."""
    resolved_lang = pick_language(lang_param=lang, accept_language=accept_language)
    return [
        ConsentPurposeResponse(
            purpose=spec.purpose,
            title=spec.localized_title(resolved_lang),
            description=spec.localized_description(resolved_lang),
            policy_version=spec.policy_version,
            retention_on_withdrawal=spec.localized_retention(resolved_lang),
        )
        for spec in CONSENT_CATALOGUE.values()
    ]


@router.get("", response_model=list[ConsentStatusResponse])
async def get_my_consents(
    actor: Annotated[ActorContext, Depends(get_current_actor)],
    db: Annotated[AsyncSession, Depends(get_db)],
    lang: str | None = Query(default=None),
    accept_language: Annotated[str | None, Header(alias="Accept-Language")] = None,
) -> list[ConsentStatusResponse]:
    """Return current consent status per purpose for the authenticated user or guest."""
    resolved_lang = pick_language(
        lang_param=lang,
        accept_language=accept_language,
        actor_lang=actor.preferred_lang,
    )
    return await list_consent_statuses(
        db,
        subject_type=actor.subject_type,
        subject_id=actor.subject_id,
        lang=resolved_lang,
    )


@router.post("", response_model=ConsentStatusResponse)
async def grant_purpose_consent(
    payload: ConsentGrantRequest,
    actor: Annotated[ActorContext, Depends(get_current_actor)],
    db: Annotated[AsyncSession, Depends(get_db)],
    lang: str | None = Query(default=None),
    accept_language: Annotated[str | None, Header(alias="Accept-Language")] = None,
) -> ConsentStatusResponse:
    """Grant explicit consent for a single purpose."""
    resolved_lang = pick_language(
        lang_param=lang,
        accept_language=accept_language,
        actor_lang=actor.preferred_lang,
    )
    record = await grant_consent(
        db,
        subject_type=actor.subject_type,
        subject_id=actor.subject_id,
        actor_role=actor.primary_role,
        purpose=payload.purpose,
        policy_version=payload.policy_version,
    )
    spec = CONSENT_CATALOGUE[record.purpose]
    return ConsentStatusResponse(
        purpose=spec.purpose,
        title=spec.localized_title(resolved_lang),
        description=spec.localized_description(resolved_lang),
        policy_version=record.policy_version,
        granted=True,
        granted_at=record.granted_at,
        withdrawn_at=None,
    )


@router.post("/{purpose}/withdraw", response_model=ConsentWithdrawResponse)
async def withdraw_purpose_consent(
    purpose: str,
    actor: Annotated[ActorContext, Depends(get_current_actor)],
    db: Annotated[AsyncSession, Depends(get_db)],
    lang: str | None = Query(default=None),
    accept_language: Annotated[str | None, Header(alias="Accept-Language")] = None,
) -> ConsentWithdrawResponse:
    """Withdraw consent for an optional purpose and explain any retention consequences."""
    resolved_lang = pick_language(
        lang_param=lang,
        accept_language=accept_language,
        actor_lang=actor.preferred_lang,
    )
    record, explanation = await withdraw_consent(
        db,
        subject_type=actor.subject_type,
        subject_id=actor.subject_id,
        actor_role=actor.primary_role,
        purpose=purpose,
        lang=resolved_lang,
    )
    return ConsentWithdrawResponse(
        purpose=record.purpose,
        granted=False,
        withdrawn_at=record.withdrawn_at or record.granted_at,
        retention_explanation=explanation,
    )
