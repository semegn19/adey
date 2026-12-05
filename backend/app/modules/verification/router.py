"""Verification application and human-verifier endpoints (FR-005 to FR-009)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.storage import StorageAdapter, get_storage_adapter
from app.core.audit import record_audit_event
from app.core.config import get_settings
from app.core.database import get_db
from app.core.dependencies import ActorContext, require_registered_user, require_roles
from app.core.exceptions import ForbiddenError
from app.core.uploads import MAX_EVIDENCE_UPLOAD_BYTES, read_bounded_upload
from app.modules.verification.schemas import (
    EvidenceRefResponse,
    OrganizationApplicationRequest,
    ProfessionalApplicationRequest,
    VerificationApplicationResponse,
    VerificationStatus,
    VerifierReviewRequest,
)
from app.modules.verification.service import (
    apply_organization,
    apply_professional,
    attach_evidence,
    download_evidence_for_verifier,
    list_applications_for_user,
    list_verifier_queue,
    review_application,
)

verification_router = APIRouter(prefix="/verification", tags=["verification"])
verifier_router = APIRouter(prefix="/verifier", tags=["human-verifier"])


@verification_router.post(
    "/apply/professional",
    response_model=VerificationApplicationResponse,
    status_code=status.HTTP_201_CREATED,
)
async def submit_professional_application(
    payload: ProfessionalApplicationRequest,
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> VerificationApplicationResponse:
    """Apply for a human-verified professional account (FR-005)."""
    assert actor.account is not None
    return await apply_professional(db, applicant=actor.account, payload=payload)


@verification_router.post(
    "/apply/organization",
    response_model=VerificationApplicationResponse,
    status_code=status.HTTP_201_CREATED,
)
async def submit_organization_application(
    payload: OrganizationApplicationRequest,
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> VerificationApplicationResponse:
    """Apply for a human-verified organization / one-stop-centre profile (FR-006)."""
    assert actor.account is not None
    return await apply_organization(db, applicant=actor.account, payload=payload)


@verification_router.post(
    "/applications/{application_id}/evidence",
    response_model=EvidenceRefResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_verification_evidence(
    application_id: uuid.UUID,
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    storage: Annotated[StorageAdapter, Depends(get_storage_adapter)],
    evidence_type: Annotated[str, Form(min_length=2, max_length=64)],
    file: Annotated[UploadFile, File(...)],
) -> EvidenceRefResponse:
    """Upload supporting evidence encrypted at rest for human verification review."""
    assert actor.account is not None
    content = await read_bounded_upload(
        file,
        max_bytes=min(get_settings().MAX_UPLOAD_BYTES, MAX_EVIDENCE_UPLOAD_BYTES),
    )
    return await attach_evidence(
        db,
        storage=storage,
        application_id=application_id,
        applicant=actor.account,
        evidence_type=evidence_type,
        filename=file.filename or "evidence.bin",
        content=content,
    )


class FaydaDemoRequest(BaseModel):
    verified: bool = True


class FaydaDemoResponse(BaseModel):
    is_fayda_verified_dummy: bool
    roles: list[str]
    notice: str


@verification_router.post("/fayda-demo", response_model=FaydaDemoResponse)
async def toggle_fayda_demo_verification(
    payload: FaydaDemoRequest,
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> FaydaDemoResponse:
    """Toggle non-production prototype Fayda badge for Walking Buddy rehearsal."""
    settings = get_settings()
    if settings.APP_ENV == "production":
        raise ForbiddenError(
            "Prototype Fayda simulation is disabled in production.",
            code="fayda_demo_disabled",
        )
    assert actor.account is not None
    account = actor.account
    account.is_fayda_verified_dummy = payload.verified
    if payload.verified and not account.fayda_dummy_ref:
        account.fayda_dummy_ref = f"FAYDA-SIM-{str(account.id)[:8].upper()}"
    next_roles = list(account.roles)
    if payload.verified and "restricted_user" not in next_roles:
        next_roles.append("restricted_user")
    elif not payload.verified and "restricted_user" in next_roles:
        next_roles = [r for r in next_roles if r != "restricted_user"]
    account.roles = next_roles

    await record_audit_event(
        db,
        actor_type="user",
        actor_id=account.id,
        actor_role=actor.primary_role,
        action="verification.fayda_demo_updated",
        resource_type="user_account",
        resource_id=account.id,
        metadata_safe={"verified": payload.verified},
    )
    await db.commit()
    await db.refresh(account)
    return FaydaDemoResponse(
        is_fayda_verified_dummy=account.is_fayda_verified_dummy,
        roles=list(account.roles),
        notice="Prototype verification state updated. Real Fayda integration is not active.",
    )


@verification_router.get(
    "/my-applications",
    response_model=list[VerificationApplicationResponse],
)
async def get_my_applications(
    actor: Annotated[ActorContext, Depends(require_registered_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[VerificationApplicationResponse]:
    """View verification status for applications submitted by the current user."""
    return await list_applications_for_user(db, applicant_user_id=actor.subject_id)


@verifier_router.get(
    "/applications",
    response_model=list[VerificationApplicationResponse],
)
async def get_verifier_queue(
    _: Annotated[ActorContext, Depends(require_roles("human_verifier", "admin"))],
    db: Annotated[AsyncSession, Depends(get_db)],
    status_filter: Annotated[VerificationStatus | None, Query(alias="status")] = None,
    target_type: Annotated[str | None, Query()] = None,
) -> list[VerificationApplicationResponse]:
    """List verification applications for human reviewers (FR-007)."""
    return await list_verifier_queue(db, status_filter=status_filter, target_type=target_type)


@verifier_router.get("/applications/{application_id}/evidence/{evidence_id}")
async def get_evidence_file(
    application_id: uuid.UUID,
    evidence_id: uuid.UUID,
    actor: Annotated[ActorContext, Depends(require_roles("human_verifier", "admin"))],
    db: Annotated[AsyncSession, Depends(get_db)],
    storage: Annotated[StorageAdapter, Depends(get_storage_adapter)],
) -> Response:
    """Decrypt and return verification evidence exclusively to an authorized human verifier."""
    assert actor.account is not None
    plaintext, filename = await download_evidence_for_verifier(
        db,
        storage=storage,
        application_id=application_id,
        evidence_id=evidence_id,
        reviewer=actor.account,
        reviewer_role=actor.primary_role,
    )
    return Response(
        content=plaintext,
        media_type="application/octet-stream",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@verifier_router.post(
    "/applications/{application_id}/review",
    response_model=VerificationApplicationResponse,
)
async def submit_verifier_decision(
    application_id: uuid.UUID,
    payload: VerifierReviewRequest,
    actor: Annotated[ActorContext, Depends(require_roles("human_verifier", "admin"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> VerificationApplicationResponse:
    """Record a human verifier decision (FR-008, FR-009)."""
    assert actor.account is not None
    return await review_application(
        db,
        application_id=application_id,
        reviewer=actor.account,
        reviewer_role=actor.primary_role,
        payload=payload,
    )
