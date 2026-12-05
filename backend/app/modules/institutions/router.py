"""Institutional Dashboard (F-22) and Private Service Review (F-24) API endpoints."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import ActorContext, require_registered_user, require_roles
from app.modules.directory.schemas import PublicOrganizationResponse, ServiceListingResponse
from app.modules.institutions.schemas import (
    InstitutionAssistanceRequestView,
    InstitutionProfessionalCreateRequest,
    InstitutionProfessionalResponse,
    InstitutionReviewReplyRequest,
    InstitutionSummaryResponse,
    PrivateReviewCreateRequest,
    PrivateReviewResponse,
    UpdateAssistanceStatusRequest,
    UpdateOrganizationProfileRequest,
    UpdateOrgListingRequest,
    UpdateProfessionalSelfProfileRequest,
)
from app.modules.institutions.service import (
    get_org_profile,
    get_professional_self_profile,
    list_escalated_reviews_for_admin,
    list_my_institutions,
    list_org_assistance_requests,
    list_org_professionals,
    list_org_reviews,
    register_org_professional,
    respond_to_org_review,
    submit_private_review,
    update_org_assistance_status,
    update_org_listing,
    update_org_profile,
    update_professional_self_profile,
)

institution_router = APIRouter(prefix="/institution", tags=["institutions"])
directory_reviews_router = APIRouter(prefix="/directory/organizations", tags=["directory"])
admin_reviews_router = APIRouter(prefix="/admin/reviews", tags=["admin"])


@institution_router.get("/me", response_model=list[InstitutionSummaryResponse])
async def get_my_organizations(
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[InstitutionSummaryResponse]:
    """List verified partner organizations the caller belongs to."""
    return await list_my_institutions(db, user_id=actor.subject_id)


@institution_router.get("/professional/me", response_model=InstitutionProfessionalResponse)
async def get_my_professional_profile(
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> InstitutionProfessionalResponse:
    """Return the signed-in professional's profile and institution affiliation."""
    return await get_professional_self_profile(db, user_id=actor.subject_id)


@institution_router.patch("/professional/me", response_model=InstitutionProfessionalResponse)
async def edit_my_professional_profile(
    payload: UpdateProfessionalSelfProfileRequest,
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> InstitutionProfessionalResponse:
    """Allow a verified professional to update their consultation profile."""
    return await update_professional_self_profile(db, user_id=actor.subject_id, payload=payload)


@institution_router.get("/{org_id}/profile", response_model=PublicOrganizationResponse)
async def get_organization_profile_for_member(
    org_id: uuid.UUID,
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PublicOrganizationResponse:
    """Return full organization profile for a member of the institution."""
    return await get_org_profile(db, org_id=org_id, user_id=actor.subject_id)


@institution_router.patch("/{org_id}/profile", response_model=PublicOrganizationResponse)
async def edit_organization_profile(
    org_id: uuid.UUID,
    payload: UpdateOrganizationProfileRequest,
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PublicOrganizationResponse:
    """Update organization profile details (org_admin only)."""
    return await update_org_profile(
        db,
        org_id=org_id,
        user_id=actor.subject_id,
        payload=payload,
    )


@institution_router.get(
    "/{org_id}/professionals",
    response_model=list[InstitutionProfessionalResponse],
)
async def get_organization_professionals(
    org_id: uuid.UUID,
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[InstitutionProfessionalResponse]:
    """List professionals registered under this organization."""
    return await list_org_professionals(db, org_id=org_id, user_id=actor.subject_id)


@institution_router.post(
    "/{org_id}/professionals",
    response_model=InstitutionProfessionalResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_organization_professional(
    org_id: uuid.UUID,
    payload: InstitutionProfessionalCreateRequest,
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> InstitutionProfessionalResponse:
    """Register a professional account tied to this verified organization (org_admin only)."""
    return await register_org_professional(
        db,
        org_id=org_id,
        admin_user_id=actor.subject_id,
        payload=payload,
    )


@institution_router.get("/{org_id}/requests", response_model=list[InstitutionAssistanceRequestView])
async def get_organization_requests(
    org_id: uuid.UUID,
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[InstitutionAssistanceRequestView]:
    """View assistance requests explicitly submitted to this organization (FR-221, FR-222)."""
    return await list_org_assistance_requests(db, org_id=org_id, user_id=actor.subject_id)


@institution_router.patch(
    "/{org_id}/requests/{request_id}",
    response_model=InstitutionAssistanceRequestView,
)
async def set_organization_request_status(
    org_id: uuid.UUID,
    request_id: uuid.UUID,
    payload: UpdateAssistanceStatusRequest,
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> InstitutionAssistanceRequestView:
    """Update status on an assistance request belonging to this organization."""
    return await update_org_assistance_status(
        db,
        org_id=org_id,
        request_id=request_id,
        user_id=actor.subject_id,
        new_status=payload.status,
    )


@institution_router.patch("/{org_id}/listings/{listing_id}", response_model=ServiceListingResponse)
async def edit_organization_listing(
    org_id: uuid.UUID,
    listing_id: uuid.UUID,
    payload: UpdateOrgListingRequest,
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ServiceListingResponse:
    """Update operating hours and referral status on an approved org listing (org_admin)."""
    return await update_org_listing(
        db,
        org_id=org_id,
        listing_id=listing_id,
        user_id=actor.subject_id,
        payload=payload,
    )


@institution_router.get("/{org_id}/reviews", response_model=list[PrivateReviewResponse])
async def get_organization_reviews(
    org_id: uuid.UUID,
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[PrivateReviewResponse]:
    """View anonymous private feedback submitted for this organization (FR-240, FR-241)."""
    return await list_org_reviews(db, org_id=org_id, user_id=actor.subject_id)


@institution_router.post(
    "/{org_id}/reviews/{review_id}/respond",
    response_model=PrivateReviewResponse,
)
async def reply_to_organization_review(
    org_id: uuid.UUID,
    review_id: uuid.UUID,
    payload: InstitutionReviewReplyRequest,
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PrivateReviewResponse:
    """Record an institutional response to private service feedback."""
    return await respond_to_org_review(
        db,
        org_id=org_id,
        review_id=review_id,
        user_id=actor.subject_id,
        response_text=payload.institution_response,
    )


@directory_reviews_router.post(
    "/{org_id}/reviews",
    response_model=PrivateReviewResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_private_institutional_review(
    org_id: uuid.UUID,
    payload: PrivateReviewCreateRequest,
    _: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PrivateReviewResponse:
    """Submit anonymous private feedback about an approved institution (FR-240 to FR-243)."""
    return await submit_private_review(db, org_id=org_id, payload=payload)


@admin_reviews_router.get("/escalated", response_model=list[PrivateReviewResponse])
async def get_escalated_reviews(
    _: Annotated[ActorContext, Depends(require_roles("admin"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[PrivateReviewResponse]:
    """Allow platform administrators to inspect reviews escalated for systemic action."""
    return await list_escalated_reviews_for_admin(db)
