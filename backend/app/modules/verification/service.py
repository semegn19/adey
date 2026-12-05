"""Human-verification application & review service (FR-005 to FR-009)."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.storage import StorageAdapter
from app.core.audit import record_audit_event
from app.core.exceptions import AppError, ConflictError, ForbiddenError, NotFoundError
from app.core.uploads import validate_evidence_upload
from app.modules.auth.models import UserAccount
from app.modules.verification.models import (
    Organization,
    OrganizationMember,
    ProfessionalProfile,
    VerificationApplication,
    VerificationEvidenceRef,
)
from app.modules.verification.schemas import (
    EvidenceRefResponse,
    OrganizationApplicationRequest,
    ProfessionalApplicationRequest,
    VerificationApplicationResponse,
    VerifierReviewRequest,
)


def _add_role(account: UserAccount, role: str) -> None:
    if role not in account.roles:
        account.roles = [*account.roles, role]


def _remove_role(account: UserAccount, role: str) -> None:
    if role in account.roles:
        account.roles = [r for r in account.roles if r != role]


async def _load_evidence_map(
    db: AsyncSession,
    application_ids: list[uuid.UUID],
) -> dict[uuid.UUID, list[EvidenceRefResponse]]:
    if not application_ids:
        return {}
    rows = (
        await db.execute(
            select(VerificationEvidenceRef)
            .where(VerificationEvidenceRef.application_id.in_(application_ids))
            .order_by(VerificationEvidenceRef.created_at)
        )
    ).scalars().all()
    grouped: dict[uuid.UUID, list[EvidenceRefResponse]] = {}
    for row in rows:
        grouped.setdefault(row.application_id, []).append(
            EvidenceRefResponse(
                id=row.id,
                evidence_type=row.evidence_type,
                original_filename=row.original_filename,
                created_at=row.created_at,
            )
        )
    return grouped


def _to_response(
    app_row: VerificationApplication,
    evidence: list[EvidenceRefResponse],
) -> VerificationApplicationResponse:
    return VerificationApplicationResponse(
        id=app_row.id,
        applicant_user_id=app_row.applicant_user_id,
        target_type=app_row.target_type,  # type: ignore[arg-type]
        target_id=app_row.target_id,
        status=app_row.status,  # type: ignore[arg-type]
        submitted_payload=app_row.submitted_payload,
        contact_checked=app_row.contact_checked,
        evidence_checked=app_row.evidence_checked,
        decision_notes=app_row.decision_notes,
        reviewed_at=app_row.reviewed_at,
        created_at=app_row.created_at,
        evidence_refs=evidence,
    )


async def apply_professional(
    db: AsyncSession,
    *,
    applicant: UserAccount,
    payload: ProfessionalApplicationRequest,
) -> VerificationApplicationResponse:
    """Create a pending professional profile and verification application."""
    existing_prof = (
        await db.execute(
            select(ProfessionalProfile).where(ProfessionalProfile.user_id == applicant.id)
        )
    ).scalar_one_or_none()
    if existing_prof is not None:
        raise ConflictError(
            "A professional profile or application already exists for this account."
        )

    if payload.organization_id is not None:
        org = (
            await db.execute(
                select(Organization.id).where(Organization.id == payload.organization_id)
            )
        ).scalar_one_or_none()
        if org is None:
            raise NotFoundError("Referenced organization not found.")

    prof = ProfessionalProfile(
        user_id=applicant.id,
        organization_id=payload.organization_id,
        specialty=payload.specialty,
        display_name=payload.display_name.strip() if payload.display_name else None,
        public_contact=payload.public_contact.strip() if payload.public_contact else None,
        location_text=payload.location_text.strip() if payload.location_text else None,
        languages=[lang.strip() for lang in payload.languages if lang.strip()],
        license_number_ref=payload.license_number_ref,
        bio_public=payload.bio_public,
        verification_status="pending",
    )
    db.add(prof)
    await db.flush()

    application = VerificationApplication(
        applicant_user_id=applicant.id,
        target_type="professional",
        target_id=prof.id,
        status="pending",
        submitted_payload={
            "specialty": payload.specialty,
            "license_number_ref": payload.license_number_ref,
            "verification_contact_notes": payload.verification_contact_notes,
        },
    )
    db.add(application)
    _add_role(applicant, "professional_applicant")
    await db.flush()

    await record_audit_event(
        db,
        actor_type="user",
        actor_id=applicant.id,
        actor_role="professional_applicant",
        action="verification.application_submitted",
        resource_type="verification_application",
        resource_id=application.id,
        metadata_safe={"target_type": "professional"},
    )
    await db.commit()
    await db.refresh(application)
    return _to_response(application, [])


async def apply_organization(
    db: AsyncSession,
    *,
    applicant: UserAccount,
    payload: OrganizationApplicationRequest,
) -> VerificationApplicationResponse:
    """Create a pending organization, org_admin membership, and verification application."""
    org = Organization(
        name=payload.name,
        org_type=payload.org_type,
        region=payload.region,
        zone=payload.zone,
        woreda=payload.woreda,
        public_contact_info=payload.public_contact_info,
        verification_status="pending",
    )
    db.add(org)
    await db.flush()

    member = OrganizationMember(
        organization_id=org.id,
        user_id=applicant.id,
        org_role="org_admin",
    )
    db.add(member)

    application = VerificationApplication(
        applicant_user_id=applicant.id,
        target_type="organization",
        target_id=org.id,
        status="pending",
        submitted_payload={
            "name": payload.name,
            "org_type": payload.org_type,
            "region": payload.region,
            "verification_contact_notes": payload.verification_contact_notes,
        },
    )
    db.add(application)
    _add_role(applicant, "organization_applicant")
    await db.flush()

    await record_audit_event(
        db,
        actor_type="user",
        actor_id=applicant.id,
        actor_role="organization_applicant",
        action="verification.application_submitted",
        resource_type="verification_application",
        resource_id=application.id,
        metadata_safe={"target_type": "organization"},
    )
    await db.commit()
    await db.refresh(application)
    return _to_response(application, [])


async def attach_evidence(
    db: AsyncSession,
    *,
    storage: StorageAdapter,
    application_id: uuid.UUID,
    applicant: UserAccount,
    evidence_type: str,
    filename: str,
    content: bytes,
) -> EvidenceRefResponse:
    """Encrypt and store supporting verification evidence for an applicant's application."""
    application = (
        await db.execute(
            select(VerificationApplication).where(VerificationApplication.id == application_id)
        )
    ).scalar_one_or_none()
    if application is None:
        raise NotFoundError("Verification application not found.")
    if application.applicant_user_id != applicant.id:
        raise ForbiddenError("Only the applicant may attach evidence to this application.")
    safe_name, ext = validate_evidence_upload(filename, content)

    storage_ref = await storage.save_encrypted(
        content,
        namespace="verification_evidence",
        extension=ext,
    )
    ref = VerificationEvidenceRef(
        application_id=application.id,
        evidence_type=evidence_type,
        storage_ref=storage_ref,
        original_filename=safe_name,
    )
    db.add(ref)
    await db.flush()

    await record_audit_event(
        db,
        actor_type="user",
        actor_id=applicant.id,
        actor_role="applicant",
        action="verification.evidence_uploaded",
        resource_type="verification_evidence",
        resource_id=ref.id,
        metadata_safe={"application_id": str(application.id), "evidence_type": evidence_type},
    )
    await db.commit()
    await db.refresh(ref)
    return EvidenceRefResponse(
        id=ref.id,
        evidence_type=ref.evidence_type,
        original_filename=ref.original_filename,
        created_at=ref.created_at,
    )


async def list_applications_for_user(
    db: AsyncSession,
    *,
    applicant_user_id: uuid.UUID,
) -> list[VerificationApplicationResponse]:
    rows = (
        await db.execute(
            select(VerificationApplication)
            .where(VerificationApplication.applicant_user_id == applicant_user_id)
            .order_by(desc(VerificationApplication.created_at))
        )
    ).scalars().all()
    ev_map = await _load_evidence_map(db, [r.id for r in rows])
    return [_to_response(r, ev_map.get(r.id, [])) for r in rows]


async def list_verifier_queue(
    db: AsyncSession,
    *,
    status_filter: str | None = None,
    target_type: str | None = None,
) -> list[VerificationApplicationResponse]:
    stmt = select(VerificationApplication).order_by(VerificationApplication.created_at)
    if status_filter is not None:
        stmt = stmt.where(VerificationApplication.status == status_filter)
    if target_type is not None:
        stmt = stmt.where(VerificationApplication.target_type == target_type)
    rows = (await db.execute(stmt)).scalars().all()
    ev_map = await _load_evidence_map(db, [r.id for r in rows])
    return [_to_response(r, ev_map.get(r.id, [])) for r in rows]


async def download_evidence_for_verifier(
    db: AsyncSession,
    *,
    storage: StorageAdapter,
    application_id: uuid.UUID,
    evidence_id: uuid.UUID,
    reviewer: UserAccount,
    reviewer_role: str,
) -> tuple[bytes, str]:
    ref = (
        await db.execute(
            select(VerificationEvidenceRef).where(
                VerificationEvidenceRef.id == evidence_id,
                VerificationEvidenceRef.application_id == application_id,
            )
        )
    ).scalar_one_or_none()
    if ref is None:
        raise NotFoundError("Evidence file not found.")

    plaintext = await storage.read_decrypted(ref.storage_ref)
    await record_audit_event(
        db,
        actor_type="user",
        actor_id=reviewer.id,
        actor_role=reviewer_role,
        action="verification.evidence_viewed",
        resource_type="verification_evidence",
        resource_id=ref.id,
        metadata_safe={"application_id": str(application_id)},
    )
    await db.commit()
    return plaintext, ref.original_filename


async def review_application(
    db: AsyncSession,
    *,
    application_id: uuid.UUID,
    reviewer: UserAccount,
    reviewer_role: str,
    payload: VerifierReviewRequest,
) -> VerificationApplicationResponse:
    """Apply human verifier decision with mandatory FR-008 contact & evidence checks."""
    application = (
        await db.execute(
            select(VerificationApplication).where(VerificationApplication.id == application_id)
        )
    ).scalar_one_or_none()
    if application is None:
        raise NotFoundError("Verification application not found.")

    if payload.decision == "approved" and (
        not payload.contact_checked or not payload.evidence_checked
    ):
        raise AppError(
            "Both contact verification and evidence review must be confirmed before approval.",
            code="verification_checks_incomplete",
        )

    now = datetime.now(UTC)
    application.status = payload.decision
    application.reviewer_user_id = reviewer.id
    application.contact_checked = payload.contact_checked
    application.evidence_checked = payload.evidence_checked
    application.decision_notes = payload.decision_notes
    application.reviewed_at = now

    applicant = (
        await db.execute(select(UserAccount).where(UserAccount.id == application.applicant_user_id))
    ).scalar_one()

    verified_at = now if payload.decision == "approved" else None
    if application.target_type == "professional":
        prof = (
            await db.execute(
                select(ProfessionalProfile).where(ProfessionalProfile.id == application.target_id)
            )
        ).scalar_one()
        prof.verification_status = payload.decision
        prof.verified_at = verified_at
        if payload.decision == "approved":
            _add_role(applicant, "verified_professional")
        elif payload.decision in ("rejected", "suspended"):
            _remove_role(applicant, "verified_professional")
    else:
        org = (
            await db.execute(select(Organization).where(Organization.id == application.target_id))
        ).scalar_one()
        org.verification_status = payload.decision
        org.verified_at = verified_at
        if payload.decision == "approved":
            _add_role(applicant, "verified_organization")
        elif payload.decision in ("rejected", "suspended"):
            _remove_role(applicant, "verified_organization")

    await record_audit_event(
        db,
        actor_type="user",
        actor_id=reviewer.id,
        actor_role=reviewer_role,
        action=f"verification.{payload.decision}",
        resource_type="verification_application",
        resource_id=application.id,
        metadata_safe={
            "target_type": application.target_type,
            "target_id": str(application.target_id),
            "contact_checked": payload.contact_checked,
            "evidence_checked": payload.evidence_checked,
        },
    )
    await db.commit()
    await db.refresh(application)
    ev_map = await _load_evidence_map(db, [application.id])
    return _to_response(application, ev_map.get(application.id, []))
