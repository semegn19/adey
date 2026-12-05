"""Institutional dashboard & anonymous private review service (F-22, F-24)."""

import secrets
import uuid
from datetime import UTC, datetime

from sqlalchemy import desc, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.core.security import FieldEncryptor, hash_password
from app.modules.auth.models import PublicProfile, UserAccount
from app.modules.auth.service import _pick_unique_handle
from app.modules.directory.models import AssistanceRequest, ServiceListing
from app.modules.directory.schemas import PublicOrganizationResponse, ServiceListingResponse
from app.modules.directory.service import _listing_to_response, _org_to_response
from app.modules.institutions.models import InstitutionalReview
from app.modules.institutions.schemas import (
    InstitutionAssistanceRequestView,
    InstitutionProfessionalCreateRequest,
    InstitutionProfessionalResponse,
    InstitutionSummaryResponse,
    PrivateReviewCreateRequest,
    PrivateReviewResponse,
    UpdateOrganizationProfileRequest,
    UpdateOrgListingRequest,
    UpdateProfessionalSelfProfileRequest,
)
from app.modules.verification.models import (
    Organization,
    OrganizationMember,
    ProfessionalProfile,
)

REVIEW_PRIVACY_WARNING = (
    "Your review is sent privately to the institution and never published publicly. "
    "Avoid including names, phone numbers, or identifying case details (FR-243)."
)


async def _ensure_org_member(
    db: AsyncSession,
    *,
    org_id: uuid.UUID,
    user_id: uuid.UUID,
    require_admin: bool = False,
) -> tuple[Organization, OrganizationMember]:
    org = (
        await db.execute(
            select(Organization).where(
                Organization.id == org_id,
                Organization.verification_status == "approved",
            )
        )
    ).scalar_one_or_none()
    if org is None:
        raise NotFoundError("Approved organization not found.")

    member = (
        await db.execute(
            select(OrganizationMember).where(
                OrganizationMember.organization_id == org_id,
                OrganizationMember.user_id == user_id,
            )
        )
    ).scalar_one_or_none()
    if member is None:
        raise ForbiddenError("You do not belong to this organization's dashboard.")
    if require_admin and member.org_role != "org_admin":
        raise ForbiddenError("Organization admin role is required for this action.")
    return org, member


async def list_my_institutions(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
) -> list[InstitutionSummaryResponse]:
    rows = (
        await db.execute(
            select(Organization, OrganizationMember)
            .join(OrganizationMember, OrganizationMember.organization_id == Organization.id)
            .where(
                OrganizationMember.user_id == user_id,
                Organization.verification_status == "approved",
            )
        )
    ).all()
    return [
        InstitutionSummaryResponse(
            organization_id=org.id,
            name=org.name,
            org_type=org.org_type,
            region=org.region,
            org_role=mem.org_role,
            allows_assistance_requests=org.allows_assistance_requests,
        )
        for org, mem in rows
    ]


async def list_org_assistance_requests(
    db: AsyncSession,
    *,
    org_id: uuid.UUID,
    user_id: uuid.UUID,
) -> list[InstitutionAssistanceRequestView]:
    await _ensure_org_member(db, org_id=org_id, user_id=user_id)
    rows = (
        await db.execute(
            select(AssistanceRequest)
            .where(AssistanceRequest.organization_id == org_id)
            .order_by(desc(AssistanceRequest.created_at))
        )
    ).scalars().all()
    encryptor = FieldEncryptor()
    return [
        InstitutionAssistanceRequestView(
            id=r.id,
            service_listing_id=r.service_listing_id,
            help_category=r.help_category,
            requester_type=r.requester_type,
            contact_info=(
                encryptor.decrypt_text(r.contact_info_encrypted)
                if r.contact_info_encrypted
                else None
            ),
            note=encryptor.decrypt_text(r.note_encrypted) if r.note_encrypted else None,
            status=r.status,
            created_at=r.created_at,
            updated_at=r.updated_at,
        )
        for r in rows
    ]


async def update_org_assistance_status(
    db: AsyncSession,
    *,
    org_id: uuid.UUID,
    request_id: uuid.UUID,
    user_id: uuid.UUID,
    new_status: str,
) -> InstitutionAssistanceRequestView:
    await _ensure_org_member(db, org_id=org_id, user_id=user_id)
    req = (
        await db.execute(
            select(AssistanceRequest).where(
                AssistanceRequest.id == request_id,
                AssistanceRequest.organization_id == org_id,
            )
        )
    ).scalar_one_or_none()
    if req is None:
        raise NotFoundError("Assistance request not found for this organization.")

    req.status = new_status
    await record_audit_event(
        db,
        actor_type="user",
        actor_id=user_id,
        actor_role="org_member",
        action="institution.assistance_status_updated",
        resource_type="assistance_request",
        resource_id=req.id,
        metadata_safe={"organization_id": str(org_id), "status": new_status},
    )
    await db.commit()
    await db.refresh(req)
    encryptor = FieldEncryptor()
    return InstitutionAssistanceRequestView(
        id=req.id,
        service_listing_id=req.service_listing_id,
        help_category=req.help_category,
        requester_type=req.requester_type,
        contact_info=(
            encryptor.decrypt_text(req.contact_info_encrypted)
            if req.contact_info_encrypted
            else None
        ),
        note=encryptor.decrypt_text(req.note_encrypted) if req.note_encrypted else None,
        status=req.status,
        created_at=req.created_at,
        updated_at=req.updated_at,
    )


async def update_org_listing(
    db: AsyncSession,
    *,
    org_id: uuid.UUID,
    listing_id: uuid.UUID,
    user_id: uuid.UUID,
    payload: UpdateOrgListingRequest,
) -> ServiceListingResponse:
    """Allow verified org_admin to update hours/referral status on their own approved listing."""
    await _ensure_org_member(db, org_id=org_id, user_id=user_id, require_admin=True)
    listing = (
        await db.execute(
            select(ServiceListing).where(
                ServiceListing.id == listing_id,
                ServiceListing.organization_id == org_id,
                ServiceListing.verification_status == "approved",
            )
        )
    ).scalar_one_or_none()
    if listing is None:
        raise NotFoundError("Approved service listing not found for this organization.")

    if payload.operating_hours is not None:
        listing.operating_hours = payload.operating_hours.strip()
    if payload.accepts_referrals is not None:
        listing.accepts_referrals = payload.accepts_referrals
    listing.last_checked_at = datetime.now(UTC)

    await record_audit_event(
        db,
        actor_type="user",
        actor_id=user_id,
        actor_role="org_admin",
        action="institution.listing_updated",
        resource_type="service_listing",
        resource_id=listing.id,
        metadata_safe={"organization_id": str(org_id)},
    )
    await db.commit()
    await db.refresh(listing)
    return _listing_to_response(listing, lang="en")


def _review_to_response(
    row: InstitutionalReview,
    *,
    include_warning: bool = False,
) -> PrivateReviewResponse:
    return PrivateReviewResponse(
        id=row.id,
        organization_id=row.organization_id,
        service_listing_id=row.service_listing_id,
        service_quality_score=row.service_quality_score,
        accessibility_score=row.accessibility_score,
        missing_services=list(row.missing_services),
        accessibility_issues=list(row.accessibility_issues),
        comment_sanitized=row.comment_sanitized,
        escalated_to_admin=row.escalated_to_admin,
        institution_response=row.institution_response,
        responded_at=row.responded_at,
        created_at=row.created_at,
        privacy_warning=REVIEW_PRIVACY_WARNING if include_warning else None,
    )


async def submit_private_review(
    db: AsyncSession,
    *,
    org_id: uuid.UUID,
    payload: PrivateReviewCreateRequest,
) -> PrivateReviewResponse:
    """Store anonymous private institutional review without saving reviewer user_id (FR-242)."""
    org = (
        await db.execute(
            select(Organization).where(
                Organization.id == org_id,
                Organization.verification_status == "approved",
            )
        )
    ).scalar_one_or_none()
    if org is None:
        raise NotFoundError("Approved organization not found.")

    if payload.service_listing_id is not None:
        listing = (
            await db.execute(
                select(ServiceListing.id).where(
                    ServiceListing.id == payload.service_listing_id,
                    ServiceListing.organization_id == org.id,
                )
            )
        ).scalar_one_or_none()
        if listing is None:
            raise NotFoundError("Referenced service listing does not belong to this organization.")

    row = InstitutionalReview(
        organization_id=org.id,
        service_listing_id=payload.service_listing_id,
        service_quality_score=payload.service_quality_score,
        accessibility_score=payload.accessibility_score,
        missing_services=payload.missing_services,
        accessibility_issues=payload.accessibility_issues,
        comment_sanitized=payload.comment.strip() if payload.comment else None,
        escalated_to_admin=payload.escalate_to_admin,
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return _review_to_response(row, include_warning=True)


async def list_org_reviews(
    db: AsyncSession,
    *,
    org_id: uuid.UUID,
    user_id: uuid.UUID,
) -> list[PrivateReviewResponse]:
    await _ensure_org_member(db, org_id=org_id, user_id=user_id)
    rows = (
        await db.execute(
            select(InstitutionalReview)
            .where(InstitutionalReview.organization_id == org_id)
            .order_by(desc(InstitutionalReview.created_at))
        )
    ).scalars().all()
    return [_review_to_response(r) for r in rows]


async def respond_to_org_review(
    db: AsyncSession,
    *,
    org_id: uuid.UUID,
    review_id: uuid.UUID,
    user_id: uuid.UUID,
    response_text: str,
) -> PrivateReviewResponse:
    await _ensure_org_member(db, org_id=org_id, user_id=user_id)
    row = (
        await db.execute(
            select(InstitutionalReview).where(
                InstitutionalReview.id == review_id,
                InstitutionalReview.organization_id == org_id,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise NotFoundError("Review not found for this organization.")
    row.institution_response = response_text.strip()
    row.responded_at = datetime.now(UTC)
    await db.commit()
    await db.refresh(row)
    return _review_to_response(row)


async def list_escalated_reviews_for_admin(db: AsyncSession) -> list[PrivateReviewResponse]:
    rows = (
        await db.execute(
            select(InstitutionalReview)
            .where(InstitutionalReview.escalated_to_admin.is_(True))
            .order_by(desc(InstitutionalReview.created_at))
        )
    ).scalars().all()
    return [_review_to_response(r) for r in rows]


async def get_org_profile(
    db: AsyncSession,
    *,
    org_id: uuid.UUID,
    user_id: uuid.UUID,
) -> PublicOrganizationResponse:
    org, _ = await _ensure_org_member(db, org_id=org_id, user_id=user_id)
    return _org_to_response(org, lang="en")


async def update_org_profile(
    db: AsyncSession,
    *,
    org_id: uuid.UUID,
    user_id: uuid.UUID,
    payload: UpdateOrganizationProfileRequest,
) -> PublicOrganizationResponse:
    """Allow verified org_admin to update their organization profile."""
    org, _ = await _ensure_org_member(db, org_id=org_id, user_id=user_id, require_admin=True)
    if payload.name is not None:
        org.name = payload.name.strip()
    if payload.org_type is not None:
        org.org_type = payload.org_type
    if payload.region is not None:
        org.region = payload.region.strip()
    if payload.zone is not None:
        org.zone = payload.zone.strip() or None
    if payload.woreda is not None:
        org.woreda = payload.woreda.strip() or None
    if payload.description_en is not None:
        desc_map = dict(org.description_i18n or {})
        desc_map["en"] = payload.description_en.strip()
        org.description_i18n = desc_map
    if payload.services_offered is not None:
        org.services_offered = [s.strip() for s in payload.services_offered if s.strip()]
    if payload.accessibility_tags is not None:
        org.accessibility_tags = [t.strip() for t in payload.accessibility_tags if t.strip()]
    if payload.public_contact_info is not None:
        org.public_contact_info = payload.public_contact_info
    if payload.allows_assistance_requests is not None:
        org.allows_assistance_requests = payload.allows_assistance_requests

    await record_audit_event(
        db,
        actor_type="user",
        actor_id=user_id,
        actor_role="org_admin",
        action="institution.profile_updated",
        resource_type="organization",
        resource_id=org.id,
        metadata_safe={"organization_id": str(org.id)},
    )
    await db.commit()
    await db.refresh(org)
    return _org_to_response(org, lang="en")


def _prof_to_institution_response(
    prof: ProfessionalProfile,
    acc: UserAccount,
    pub: PublicProfile,
    org_name: str | None,
) -> InstitutionProfessionalResponse:
    return InstitutionProfessionalResponse(
        id=prof.id,
        user_id=acc.id,
        public_profile_id=pub.id,
        pseudonym_handle=pub.pseudonym_handle,
        email=acc.email,
        phone=acc.phone,
        display_name=(prof.display_name or pub.pseudonym_handle).strip(),
        specialty=prof.specialty,
        public_contact=prof.public_contact,
        location_text=prof.location_text,
        languages=list(prof.languages or []),
        license_number_ref=prof.license_number_ref,
        bio_public=prof.bio_public,
        organization_id=prof.organization_id,
        organization_name=org_name,
        verification_status=prof.verification_status,
        verified_at=prof.verified_at,
        created_at=prof.created_at,
    )


async def list_org_professionals(
    db: AsyncSession,
    *,
    org_id: uuid.UUID,
    user_id: uuid.UUID,
) -> list[InstitutionProfessionalResponse]:
    org, _ = await _ensure_org_member(db, org_id=org_id, user_id=user_id)
    rows = (
        await db.execute(
            select(ProfessionalProfile, UserAccount, PublicProfile)
            .join(UserAccount, UserAccount.id == ProfessionalProfile.user_id)
            .join(PublicProfile, PublicProfile.user_id == ProfessionalProfile.user_id)
            .where(ProfessionalProfile.organization_id == org.id)
            .order_by(desc(ProfessionalProfile.created_at))
        )
    ).all()
    return [_prof_to_institution_response(prof, acc, pub, org.name) for prof, acc, pub in rows]


async def register_org_professional(
    db: AsyncSession,
    *,
    org_id: uuid.UUID,
    admin_user_id: uuid.UUID,
    payload: InstitutionProfessionalCreateRequest,
) -> InstitutionProfessionalResponse:
    """Allow an approved organization admin to register a professional tied to their org."""
    org, _ = await _ensure_org_member(
        db, org_id=org_id, user_id=admin_user_id, require_admin=True
    )

    conditions = []
    if payload.phone is not None:
        conditions.append(UserAccount.phone == payload.phone)
    if payload.email is not None:
        conditions.append(UserAccount.email == payload.email)
    if conditions:
        existing = (
            await db.execute(select(UserAccount.id).where(or_(*conditions)))
        ).scalar_one_or_none()
        if existing is not None:
            raise ConflictError("An account with that email or phone already exists.")

    handle = await _pick_unique_handle(db, payload.pseudonym_handle)
    now = datetime.now(UTC)

    account = UserAccount(
        phone=payload.phone,
        email=payload.email,
        password_hash=hash_password(payload.password),
        roles=["user", "verified_professional"],
    )
    db.add(account)
    await db.flush()

    profile = PublicProfile(
        user_id=account.id,
        pseudonym_handle=handle,
        avatar_seed=secrets.token_hex(8),
        bio=payload.bio_public[:280] if payload.bio_public else None,
    )
    db.add(profile)
    await db.flush()

    prof = ProfessionalProfile(
        user_id=account.id,
        organization_id=org.id,
        specialty=payload.specialty,
        display_name=payload.display_name.strip(),
        public_contact=payload.public_contact.strip() if payload.public_contact else None,
        location_text=payload.location_text.strip() if payload.location_text else None,
        languages=[lang.strip() for lang in payload.languages if lang.strip()],
        license_number_ref=(
            payload.license_number_ref.strip() if payload.license_number_ref else None
        ),
        bio_public=payload.bio_public.strip() if payload.bio_public else None,
        verification_status="approved",
        verified_at=now,
    )
    db.add(prof)
    await db.flush()

    await record_audit_event(
        db,
        actor_type="user",
        actor_id=admin_user_id,
        actor_role="org_admin",
        action="institution.professional_registered",
        resource_type="professional_profile",
        resource_id=prof.id,
        metadata_safe={"organization_id": str(org.id), "specialty": prof.specialty},
    )
    await db.commit()
    await db.refresh(prof)
    return _prof_to_institution_response(prof, account, profile, org.name)


async def get_professional_self_profile(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
) -> InstitutionProfessionalResponse:
    row = (
        await db.execute(
            select(ProfessionalProfile, UserAccount, PublicProfile, Organization.name)
            .join(UserAccount, UserAccount.id == ProfessionalProfile.user_id)
            .join(PublicProfile, PublicProfile.user_id == ProfessionalProfile.user_id)
            .outerjoin(Organization, Organization.id == ProfessionalProfile.organization_id)
            .where(ProfessionalProfile.user_id == user_id)
        )
    ).first()
    if row is None:
        raise NotFoundError("Professional profile not found for this account.")
    prof, acc, pub, org_name = row
    return _prof_to_institution_response(prof, acc, pub, org_name)


async def update_professional_self_profile(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    payload: UpdateProfessionalSelfProfileRequest,
) -> InstitutionProfessionalResponse:
    row = (
        await db.execute(
            select(ProfessionalProfile, UserAccount, PublicProfile, Organization.name)
            .join(UserAccount, UserAccount.id == ProfessionalProfile.user_id)
            .join(PublicProfile, PublicProfile.user_id == ProfessionalProfile.user_id)
            .outerjoin(Organization, Organization.id == ProfessionalProfile.organization_id)
            .where(ProfessionalProfile.user_id == user_id)
        )
    ).first()
    if row is None:
        raise NotFoundError("Professional profile not found for this account.")
    prof, acc, pub, org_name = row

    if payload.pseudonym_handle is not None and payload.pseudonym_handle != pub.pseudonym_handle:
        taken = (
            await db.execute(
                select(PublicProfile.id).where(
                    PublicProfile.pseudonym_handle == payload.pseudonym_handle
                )
            )
        ).scalar_one_or_none()
        if taken is not None:
            raise ConflictError("That pseudonym handle is already in use.")
        pub.pseudonym_handle = payload.pseudonym_handle

    if payload.display_name is not None:
        prof.display_name = payload.display_name.strip()
    if payload.specialty is not None:
        prof.specialty = payload.specialty
    if payload.public_contact is not None:
        prof.public_contact = payload.public_contact.strip() or None
    if payload.location_text is not None:
        prof.location_text = payload.location_text.strip() or None
    if payload.languages is not None:
        prof.languages = [lang.strip() for lang in payload.languages if lang.strip()]
    if payload.license_number_ref is not None:
        prof.license_number_ref = payload.license_number_ref.strip() or None
    if payload.bio_public is not None:
        cleaned_bio = payload.bio_public.strip() or None
        prof.bio_public = cleaned_bio
        pub.bio = cleaned_bio[:280] if cleaned_bio else None

    await record_audit_event(
        db,
        actor_type="user",
        actor_id=user_id,
        actor_role="verified_professional",
        action="professional.profile_updated",
        resource_type="professional_profile",
        resource_id=prof.id,
        metadata_safe={
            "organization_id": str(prof.organization_id) if prof.organization_id else None
        },
    )
    await db.commit()
    await db.refresh(prof)
    await db.refresh(pub)
    return _prof_to_institution_response(prof, acc, pub, org_name)

