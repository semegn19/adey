"""Support Directory, Map, and Assistance Request API endpoints (F-03)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import (
    ActorContext,
    get_optional_actor,
    require_registered_user,
    require_roles,
)
from app.core.i18n import pick_language
from app.modules.directory.schemas import (
    AssistanceRequestCreate,
    AssistanceRequestResponse,
    AssistanceRequestSummaryResponse,
    PublicOrganizationResponse,
    PublicProfessionalResponse,
    ServiceListingResponse,
    ServiceListingSubmitRequest,
    VerifierListingReviewRequest,
)
from app.modules.directory.service import (
    create_assistance_request,
    get_public_listing,
    get_public_organization,
    get_public_professional,
    list_my_assistance_requests,
    list_public_listings,
    list_public_organizations,
    list_public_professionals,
    list_verifier_listings,
    review_listing,
    submit_listing,
)

directory_router = APIRouter(prefix="/directory", tags=["directory"])
verifier_directory_router = APIRouter(prefix="/verifier/listings", tags=["human-verifier"])


@directory_router.get("/listings", response_model=list[ServiceListingResponse])
async def browse_listings(
    db: Annotated[AsyncSession, Depends(get_db)],
    actor: Annotated[ActorContext | None, Depends(get_optional_actor)],
    lang: Annotated[str | None, Query()] = None,
    accept_language: Annotated[str | None, Header()] = None,
    region: Annotated[str | None, Query()] = None,
    zone: Annotated[str | None, Query()] = None,
    category: Annotated[str | None, Query()] = None,
    accepts_referrals: Annotated[bool | None, Query()] = None,
    accessibility_tag: Annotated[str | None, Query()] = None,
    lat: Annotated[float | None, Query(ge=-90, le=90)] = None,
    lng: Annotated[float | None, Query(ge=-180, le=180)] = None,
    radius_km: Annotated[float | None, Query(gt=0, le=2000)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[ServiceListingResponse]:
    """Browse approved support listings by region/category or optional stateless coordinates."""
    resolved_lang = pick_language(
        lang_param=lang,
        accept_language=accept_language,
        actor_lang=actor.preferred_lang if actor else None,
    )
    return await list_public_listings(
        db,
        lang=resolved_lang,
        region=region,
        zone=zone,
        category=category,
        accepts_referrals=accepts_referrals,
        accessibility_tag=accessibility_tag,
        lat=lat,
        lng=lng,
        radius_km=radius_km,
        limit=limit,
        offset=offset,
    )


@directory_router.get("/listings/{listing_id}", response_model=ServiceListingResponse)
async def get_listing_detail(
    listing_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    actor: Annotated[ActorContext | None, Depends(get_optional_actor)],
    lang: Annotated[str | None, Query()] = None,
    accept_language: Annotated[str | None, Header()] = None,
) -> ServiceListingResponse:
    """Retrieve a single approved service listing."""
    resolved_lang = pick_language(
        lang_param=lang,
        accept_language=accept_language,
        actor_lang=actor.preferred_lang if actor else None,
    )
    return await get_public_listing(db, listing_id=listing_id, lang=resolved_lang)


@directory_router.get("/organizations", response_model=list[PublicOrganizationResponse])
async def browse_organizations(
    db: Annotated[AsyncSession, Depends(get_db)],
    actor: Annotated[ActorContext | None, Depends(get_optional_actor)],
    lang: Annotated[str | None, Query()] = None,
    accept_language: Annotated[str | None, Header()] = None,
    org_type: Annotated[str | None, Query()] = None,
    region: Annotated[str | None, Query()] = None,
    q: Annotated[str | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[PublicOrganizationResponse]:
    """List verified support organizations eligible for assistance requests."""
    resolved_lang = pick_language(
        lang_param=lang,
        accept_language=accept_language,
        actor_lang=actor.preferred_lang if actor else None,
    )
    return await list_public_organizations(
        db,
        lang=resolved_lang,
        org_type=org_type,
        region=region,
        q=q,
        limit=limit,
        offset=offset,
    )


@directory_router.get("/organizations/{org_id}", response_model=PublicOrganizationResponse)
async def get_organization_profile(
    org_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    actor: Annotated[ActorContext | None, Depends(get_optional_actor)],
    lang: Annotated[str | None, Query()] = None,
    accept_language: Annotated[str | None, Header()] = None,
) -> PublicOrganizationResponse:
    """View a human-verified organization or one-stop-centre profile (FR-024)."""
    resolved_lang = pick_language(
        lang_param=lang,
        accept_language=accept_language,
        actor_lang=actor.preferred_lang if actor else None,
    )
    return await get_public_organization(db, org_id=org_id, lang=resolved_lang)


@directory_router.get("/professionals", response_model=list[PublicProfessionalResponse])
async def browse_professionals(
    db: Annotated[AsyncSession, Depends(get_db)],
    specialty: Annotated[str | None, Query()] = None,
    q: Annotated[str | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[PublicProfessionalResponse]:
    """List human-verified professionals with public consultation profiles."""
    return await list_public_professionals(
        db,
        specialty=specialty,
        q=q,
        limit=limit,
        offset=offset,
    )


@directory_router.get("/professionals/{prof_id}", response_model=PublicProfessionalResponse)
async def get_professional_profile(
    prof_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PublicProfessionalResponse:
    """Retrieve public consultation profile for a verified professional."""
    return await get_public_professional(db, prof_id=prof_id)


@directory_router.post(
    "/listings/submit",
    response_model=ServiceListingResponse,
    status_code=status.HTTP_201_CREATED,
)
async def submit_proposed_listing(
    payload: ServiceListingSubmitRequest,
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ServiceListingResponse:
    """Submit a proposed support listing for human verification before publication."""
    return await submit_listing(
        db,
        submitter_id=actor.subject_id,
        submitter_role=actor.primary_role,
        payload=payload,
    )


@directory_router.get(
    "/assistance-requests/me",
    response_model=list[AssistanceRequestSummaryResponse],
)
async def get_my_assistance_requests(
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[AssistanceRequestSummaryResponse]:
    """List institutional assistance and consultation requests submitted by the caller."""
    return await list_my_assistance_requests(db, user_id=actor.subject_id)


@directory_router.post(
    "/organizations/{org_id}/request-assistance",
    response_model=AssistanceRequestResponse,
    status_code=status.HTTP_201_CREATED,
)
async def submit_assistance_request(
    org_id: uuid.UUID,
    payload: AssistanceRequestCreate,
    db: Annotated[AsyncSession, Depends(get_db)],
    actor: Annotated[ActorContext | None, Depends(get_optional_actor)],
) -> AssistanceRequestResponse:
    """Request contact or in-person assistance from an enabled verified org (FR-025)."""
    return await create_assistance_request(db, org_id=org_id, actor=actor, payload=payload)


@verifier_directory_router.get("", response_model=list[ServiceListingResponse])
async def get_listings_review_queue(
    _: Annotated[ActorContext, Depends(require_roles("human_verifier", "admin"))],
    db: Annotated[AsyncSession, Depends(get_db)],
    status_filter: Annotated[str | None, Query(alias="status")] = None,
) -> list[ServiceListingResponse]:
    """View pending or all directory listings for human review."""
    return await list_verifier_listings(db, status_filter=status_filter)


@verifier_directory_router.post("/{listing_id}/review", response_model=ServiceListingResponse)
async def verify_directory_listing(
    listing_id: uuid.UUID,
    payload: VerifierListingReviewRequest,
    actor: Annotated[ActorContext, Depends(require_roles("human_verifier", "admin"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ServiceListingResponse:
    """Approve/reject a listing and verify availability & referral status (FR-022, FR-026)."""
    return await review_listing(
        db,
        listing_id=listing_id,
        reviewer_id=actor.subject_id,
        reviewer_role=actor.primary_role,
        payload=payload,
    )
