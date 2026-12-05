"""Support Directory, geospatial distance helper, and Assistance Request service."""

import math
import uuid
from datetime import UTC, datetime

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.dependencies import ActorContext
from app.core.exceptions import AppError, ForbiddenError, NotFoundError
from app.core.i18n import resolve_i18n
from app.core.security import FieldEncryptor
from app.modules.auth.models import PublicProfile, UserAccount
from app.modules.directory.models import AssistanceRequest, ServiceListing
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
from app.modules.verification.models import Organization, ProfessionalProfile

_EARTH_RADIUS_KM = 6371.0


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Compute great-circle distance in kilometers between two WGS84 coordinates."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lng2 - lng1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    return round(2 * _EARTH_RADIUS_KM * math.atan2(math.sqrt(a), math.sqrt(1 - a)), 2)


def _listing_to_response(
    row: ServiceListing,
    *,
    lang: str,
    distance_km: float | None = None,
) -> ServiceListingResponse:
    return ServiceListingResponse(
        id=row.id,
        external_ref=row.external_ref,
        organization_id=row.organization_id,
        name=resolve_i18n(row.name_i18n, requested_lang=lang),
        category=row.category,
        region=row.region,
        zone=row.zone,
        woreda=row.woreda,
        city=row.city,
        address_text=row.address_text,
        lat=row.lat,
        lng=row.lng,
        coordinate_precision=row.coordinate_precision,
        distance_km=distance_km,
        services_summary=row.services_summary,
        website=row.website,
        confidence=row.confidence,
        phone_numbers=list(row.phone_numbers),
        operating_hours=row.operating_hours,
        accepts_referrals=row.accepts_referrals,
        availability_verified=row.availability_verified,
        accessibility_tags=list(row.accessibility_tags),
        verification_status=row.verification_status,
        source_provenance=row.source_provenance,
        last_checked_at=row.last_checked_at,
    )


async def list_public_listings(
    db: AsyncSession,
    *,
    lang: str,
    region: str | None = None,
    zone: str | None = None,
    category: str | None = None,
    accepts_referrals: bool | None = None,
    accessibility_tag: str | None = None,
    lat: float | None = None,
    lng: float | None = None,
    radius_km: float | None = None,
    limit: int = 25,
    offset: int = 0,
) -> list[ServiceListingResponse]:
    """Return ONLY human-approved listings, optionally sorted by stateless lat/lng distance."""
    stmt = select(ServiceListing).where(ServiceListing.verification_status == "approved")
    if region:
        stmt = stmt.where(ServiceListing.region.ilike(region.strip()))
    if zone:
        stmt = stmt.where(ServiceListing.zone.ilike(zone.strip()))
    if category:
        stmt = stmt.where(ServiceListing.category == category)
    if accepts_referrals is not None:
        stmt = stmt.where(ServiceListing.accepts_referrals.is_(accepts_referrals))
    if accessibility_tag:
        stmt = stmt.where(ServiceListing.accessibility_tags.contains([accessibility_tag]))

    rows = (await db.execute(stmt.order_by(ServiceListing.created_at))).scalars().all()

    paired: list[tuple[ServiceListing, float | None]] = []
    use_geo = lat is not None and lng is not None
    for row in rows:
        dist: float | None = None
        if use_geo and row.lat is not None and row.lng is not None:
            dist = haversine_km(lat, lng, row.lat, row.lng)  # type: ignore[arg-type]
            if radius_km is not None and dist > radius_km:
                continue
        elif use_geo and radius_km is not None:
            continue
        paired.append((row, dist))

    if use_geo:
        paired.sort(key=lambda item: (item[1] is None, item[1] if item[1] is not None else 0.0))

    sliced = paired[offset : offset + limit]
    return [_listing_to_response(row, lang=lang, distance_km=dist) for row, dist in sliced]


async def get_public_listing(
    db: AsyncSession,
    *,
    listing_id: uuid.UUID,
    lang: str,
) -> ServiceListingResponse:
    row = (
        await db.execute(
            select(ServiceListing).where(
                ServiceListing.id == listing_id,
                ServiceListing.verification_status == "approved",
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise NotFoundError("Approved service listing not found.")
    return _listing_to_response(row, lang=lang)


def _org_to_response(org: Organization, *, lang: str) -> PublicOrganizationResponse:
    return PublicOrganizationResponse(
        id=org.id,
        name=org.name,
        org_type=org.org_type,
        region=org.region,
        zone=org.zone,
        woreda=org.woreda,
        description=resolve_i18n(org.description_i18n, requested_lang=lang),
        services_offered=list(org.services_offered),
        accessibility_tags=list(org.accessibility_tags),
        public_contact_info=org.public_contact_info,
        allows_assistance_requests=org.allows_assistance_requests,
        verification_status=org.verification_status,
        verified_at=org.verified_at,
    )


async def list_public_organizations(
    db: AsyncSession,
    *,
    lang: str,
    org_type: str | None = None,
    region: str | None = None,
    q: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[PublicOrganizationResponse]:
    """List verified support organizations in directory (FR-024, FR-025)."""
    stmt = (
        select(Organization)
        .where(Organization.verification_status == "approved")
        .order_by(Organization.created_at)
    )
    if org_type and org_type.strip().lower() != "all":
        stmt = stmt.where(Organization.org_type == org_type.strip().lower())
    if region and region.strip():
        stmt = stmt.where(Organization.region.ilike(region.strip()))

    rows = (await db.execute(stmt)).scalars().all()
    needle = q.strip().lower() if q else ""
    results: list[PublicOrganizationResponse] = []
    for org in rows:
        item = _org_to_response(org, lang=lang)
        if needle:
            contact_vals = " ".join(str(v) for v in (org.public_contact_info or {}).values())
            haystack = " ".join(
                [
                    item.name,
                    item.org_type,
                    item.region or "",
                    item.zone or "",
                    item.woreda or "",
                    item.description.text,
                    " ".join(item.services_offered),
                    " ".join(item.accessibility_tags),
                    contact_vals,
                ]
            ).lower()
            if needle not in haystack:
                continue
        results.append(item)
    return results[offset : offset + limit]


async def get_public_organization(
    db: AsyncSession,
    *,
    org_id: uuid.UUID,
    lang: str,
) -> PublicOrganizationResponse:
    org = (
        await db.execute(
            select(Organization).where(
                Organization.id == org_id,
                Organization.verification_status == "approved",
            )
        )
    ).scalar_one_or_none()
    if org is None:
        raise NotFoundError("Verified organization profile not found.")
    return _org_to_response(org, lang=lang)


async def submit_listing(
    db: AsyncSession,
    *,
    submitter_id: uuid.UUID,
    submitter_role: str,
    payload: ServiceListingSubmitRequest,
) -> ServiceListingResponse:
    """Submit a researched listing in pending state; hidden until human review."""
    if payload.organization_id is not None:
        org = (
            await db.execute(
                select(Organization.id).where(Organization.id == payload.organization_id)
            )
        ).scalar_one_or_none()
        if org is None:
            raise NotFoundError("Referenced organization not found.")

    coord_precision = (
        "exact_facility"
        if payload.lat is not None and payload.lng is not None
        else "none"
    )
    row = ServiceListing(
        organization_id=payload.organization_id,
        name_i18n=payload.name_i18n,
        category=payload.category,
        region=payload.region,
        zone=payload.zone,
        woreda=payload.woreda,
        address_text=payload.address_text,
        lat=payload.lat,
        lng=payload.lng,
        coordinate_precision=coord_precision,
        phone_numbers=[p.model_dump() for p in payload.phone_numbers],
        operating_hours=payload.operating_hours,
        accepts_referrals=False,
        availability_verified=False,
        accessibility_tags=payload.accessibility_tags,
        verification_status="pending",
        source_provenance=payload.source_provenance,
        submitted_by_user_id=submitter_id,
    )
    db.add(row)
    await db.flush()

    await record_audit_event(
        db,
        actor_type="user",
        actor_id=submitter_id,
        actor_role=submitter_role,
        action="directory.listing_submitted",
        resource_type="service_listing",
        resource_id=row.id,
        metadata_safe={"region": row.region, "category": row.category},
    )
    await db.commit()
    await db.refresh(row)
    return _listing_to_response(row, lang="en")


async def list_verifier_listings(
    db: AsyncSession,
    *,
    status_filter: str | None = None,
) -> list[ServiceListingResponse]:
    stmt = select(ServiceListing).order_by(ServiceListing.created_at)
    if status_filter:
        stmt = stmt.where(ServiceListing.verification_status == status_filter)
    rows = (await db.execute(stmt)).scalars().all()
    return [_listing_to_response(row, lang="en") for row in rows]


async def review_listing(
    db: AsyncSession,
    *,
    listing_id: uuid.UUID,
    reviewer_id: uuid.UUID,
    reviewer_role: str,
    payload: VerifierListingReviewRequest,
) -> ServiceListingResponse:
    """Human verifier approval and availability verification gate (FR-022, FR-026)."""
    row = (
        await db.execute(select(ServiceListing).where(ServiceListing.id == listing_id))
    ).scalar_one_or_none()
    if row is None:
        raise NotFoundError("Service listing not found.")

    if payload.verification_status != "approved" and (
        payload.availability_verified or payload.accepts_referrals
    ):
        raise AppError(
            "Unapproved listings cannot be marked available or accepting referrals.",
            code="invalid_availability_flag",
        )

    row.verification_status = payload.verification_status
    row.accepts_referrals = payload.accepts_referrals
    row.availability_verified = payload.availability_verified
    row.last_checked_at = datetime.now(UTC)

    await record_audit_event(
        db,
        actor_type="user",
        actor_id=reviewer_id,
        actor_role=reviewer_role,
        action=f"directory.listing_{payload.verification_status}",
        resource_type="service_listing",
        resource_id=row.id,
        metadata_safe={
            "availability_verified": row.availability_verified,
            "accepts_referrals": row.accepts_referrals,
        },
    )
    await db.commit()
    await db.refresh(row)
    return _listing_to_response(row, lang="en")


async def create_assistance_request(
    db: AsyncSession,
    *,
    org_id: uuid.UUID,
    actor: ActorContext | None,
    payload: AssistanceRequestCreate,
) -> AssistanceRequestResponse:
    """Allow registered users or guests to request assistance from an approved org (FR-025)."""
    org = (
        await db.execute(select(Organization).where(Organization.id == org_id))
    ).scalar_one_or_none()
    if org is None or org.verification_status != "approved":
        raise NotFoundError("Verified organization not found.")
    if not org.allows_assistance_requests:
        raise ForbiddenError("This organization does not accept online assistance requests.")

    if payload.service_listing_id is not None:
        listing = (
            await db.execute(
                select(ServiceListing).where(
                    ServiceListing.id == payload.service_listing_id,
                    ServiceListing.organization_id == org.id,
                    ServiceListing.verification_status == "approved",
                )
            )
        ).scalar_one_or_none()
        if listing is None:
            raise NotFoundError("Referenced service listing not found for this organization.")

    requester_type = actor.subject_type if actor is not None else "anonymous"
    requester_id = actor.subject_id if actor is not None else None

    encryptor = FieldEncryptor()
    req = AssistanceRequest(
        organization_id=org.id,
        service_listing_id=payload.service_listing_id,
        help_category=payload.help_category,
        requester_type=requester_type,
        requester_id=requester_id,
        contact_info_encrypted=(
            encryptor.encrypt_text(payload.contact_info.strip()) if payload.contact_info else None
        ),
        note_encrypted=encryptor.encrypt_text(payload.note.strip()) if payload.note else None,
        status="submitted",
    )
    db.add(req)
    await db.flush()

    await record_audit_event(
        db,
        actor_type=requester_type,
        actor_id=requester_id,
        actor_role=actor.primary_role if actor else "anonymous",
        action="directory.assistance_requested",
        resource_type="assistance_request",
        resource_id=req.id,
        metadata_safe={"organization_id": str(org.id)},
    )
    await db.commit()
    await db.refresh(req)
    return AssistanceRequestResponse(
        id=req.id,
        organization_id=req.organization_id,
        service_listing_id=req.service_listing_id,
        help_category=req.help_category,
        requester_type=req.requester_type,
        status=req.status,
        created_at=req.created_at,
    )


async def list_my_assistance_requests(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
) -> list[AssistanceRequestSummaryResponse]:
    """Return the authenticated user's own submitted assistance requests."""
    rows = (
        await db.execute(
            select(AssistanceRequest, Organization.name)
            .join(Organization, AssistanceRequest.organization_id == Organization.id)
            .where(
                AssistanceRequest.requester_type == "user",
                AssistanceRequest.requester_id == user_id,
            )
            .order_by(AssistanceRequest.created_at.desc())
        )
    ).all()
    return [
        AssistanceRequestSummaryResponse(
            id=req.id,
            organization_id=req.organization_id,
            organization_name=org_name,
            service_listing_id=req.service_listing_id,
            help_category=req.help_category,
            status=req.status,
            created_at=req.created_at,
            updated_at=req.updated_at,
        )
        for req, org_name in rows
    ]


def _professional_to_response(
    prof: ProfessionalProfile,
    pub: PublicProfile,
    org_name: str | None,
) -> PublicProfessionalResponse:
    return PublicProfessionalResponse(
        id=prof.id,
        profile_id=pub.id,
        pseudonym_handle=pub.pseudonym_handle,
        display_name=(prof.display_name or pub.pseudonym_handle).strip(),
        avatar_seed=pub.avatar_seed,
        photo_url=prof.photo_url,
        specialty=prof.specialty,
        bio_public=prof.bio_public or pub.bio,
        public_contact=prof.public_contact,
        location_text=prof.location_text,
        languages=list(prof.languages or []),
        organization_id=prof.organization_id,
        organization_name=org_name,
        verified_at=prof.verified_at,
    )


async def list_public_professionals(
    db: AsyncSession,
    *,
    specialty: str | None = None,
    q: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[PublicProfessionalResponse]:
    """Return human-approved verified professionals with public profile details for consultation."""
    stmt = (
        select(ProfessionalProfile, PublicProfile, Organization.name)
        .join(PublicProfile, PublicProfile.user_id == ProfessionalProfile.user_id)
        .join(UserAccount, UserAccount.id == ProfessionalProfile.user_id)
        .outerjoin(Organization, Organization.id == ProfessionalProfile.organization_id)
        .where(
            ProfessionalProfile.verification_status == "approved",
            UserAccount.is_active.is_(True),
        )
    )
    if specialty and specialty.strip().lower() != "all":
        clean_spec = specialty.strip().lower()
        if clean_spec == "therapist":
            stmt = stmt.where(ProfessionalProfile.specialty.in_(["therapist", "psychological"]))
        else:
            stmt = stmt.where(ProfessionalProfile.specialty == clean_spec)

    rows = (
        await db.execute(stmt.order_by(ProfessionalProfile.created_at))
    ).all()

    needle = q.strip().lower() if q else ""
    results: list[PublicProfessionalResponse] = []
    for prof, pub, org_name in rows:
        item = _professional_to_response(prof, pub, org_name)
        if needle:
            haystack = " ".join(
                [
                    item.display_name,
                    item.pseudonym_handle,
                    item.specialty,
                    item.bio_public or "",
                    item.location_text or "",
                    item.organization_name or "",
                    " ".join(item.languages),
                ]
            ).lower()
            if needle not in haystack:
                continue
        results.append(item)
    return results[offset : offset + limit]


async def get_public_professional(
    db: AsyncSession,
    *,
    prof_id: uuid.UUID,
) -> PublicProfessionalResponse:
    """Return one approved professional profile by ProfessionalProfile.id or PublicProfile.id."""
    row = (
        await db.execute(
            select(ProfessionalProfile, PublicProfile, Organization.name)
            .join(PublicProfile, PublicProfile.user_id == ProfessionalProfile.user_id)
            .join(UserAccount, UserAccount.id == ProfessionalProfile.user_id)
            .outerjoin(Organization, Organization.id == ProfessionalProfile.organization_id)
            .where(
                or_(
                    ProfessionalProfile.id == prof_id,
                    PublicProfile.id == prof_id,
                ),
                ProfessionalProfile.verification_status == "approved",
                UserAccount.is_active.is_(True),
            )
        )
    ).first()
    if row is None:
        raise NotFoundError("Verified professional profile not found.")
    prof, pub, org_name = row
    return _professional_to_response(prof, pub, org_name)
