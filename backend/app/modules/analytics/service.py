"""Privacy-preserving aggregate statistics service with k-anonymity suppression (F-14)."""

import uuid
from collections import Counter
from datetime import UTC, datetime, timedelta
from statistics import median

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import AuditEvent
from app.core.config import get_settings
from app.modules.analytics.schemas import (
    MonthlyTrendPoint,
    PlatformOverviewMetrics,
    PolicymakerAnalyticsSummary,
    RegionalGapBucket,
    RegionalSafetyBucket,
    SuppressedBucket,
)
from app.modules.auth.models import PublicProfile, RefreshToken, UserAccount
from app.modules.community.models import CircleMembership, ForumComment, ForumPost
from app.modules.directory.models import AssistanceRequest, ServiceListing
from app.modules.institutions.models import InstitutionalReview
from app.modules.messaging.models import Conversation
from app.modules.resources.models import Resource, ResourceBookmark
from app.modules.safety.models import AlertDelivery, SafetyEvent
from app.modules.self_care.models import MoodCheckIn, SelfAssessmentRecord
from app.modules.sessions.models import GroupSession, GroupSessionParticipant
from app.modules.verification.models import Organization, ProfessionalProfile
from app.modules.walking_buddy.models import WalkingBuddyMatch, WalkingBuddyRequest


def _apply_suppression(counts: dict[str, int], k: int) -> list[SuppressedBucket]:
    """Suppress non-zero buckets strictly smaller than k to prevent re-identification (FR-142)."""
    buckets: list[SuppressedBucket] = []
    for label, raw_count in sorted(counts.items()):
        if 0 < raw_count < k:
            buckets.append(SuppressedBucket(label=label, count=None, suppressed=True))
        else:
            buckets.append(SuppressedBucket(label=label, count=raw_count, suppressed=False))
    return buckets


def _suppress_opt(raw: int, k: int) -> int | None:
    return None if 0 < raw < k else raw


def _period_cutoff(period: str, now: datetime) -> datetime | None:
    if period == "30d":
        return now - timedelta(days=30)
    if period == "90d":
        return now - timedelta(days=90)
    if period == "1y":
        return now - timedelta(days=365)
    return None


def _month_keys(now: datetime, months: int = 6) -> list[str]:
    keys: list[str] = []
    year = now.year
    month = now.month
    for _ in range(months):
        keys.append(f"{year:04d}-{month:02d}")
        month -= 1
        if month == 0:
            month = 12
            year -= 1
    keys.reverse()
    return keys


async def _collect_engaged_user_ids(db: AsyncSession, since: datetime) -> set[uuid.UUID]:
    """Return distinct registered user IDs active across non-PII product events since cutoff."""
    active_ids: set[uuid.UUID] = set()
    queries = [
        select(RefreshToken.user_id).where(RefreshToken.created_at >= since).distinct(),
        select(CircleMembership.user_id).where(CircleMembership.joined_at >= since).distinct(),
        select(SelfAssessmentRecord.subject_id)
        .where(
            SelfAssessmentRecord.subject_type == "user",
            SelfAssessmentRecord.created_at >= since,
        )
        .distinct(),
        select(MoodCheckIn.subject_id)
        .where(
            MoodCheckIn.subject_type == "user",
            MoodCheckIn.created_at >= since,
        )
        .distinct(),
        select(WalkingBuddyRequest.user_id)
        .where(WalkingBuddyRequest.created_at >= since)
        .distinct(),
        select(GroupSessionParticipant.user_id)
        .where(GroupSessionParticipant.joined_at >= since)
        .distinct(),
        select(SafetyEvent.user_id).where(SafetyEvent.created_at >= since).distinct(),
        select(Conversation.initiator_user_id)
        .where(Conversation.created_at >= since)
        .distinct(),
        select(AssistanceRequest.requester_id)
        .where(
            AssistanceRequest.requester_type == "user",
            AssistanceRequest.requester_id.is_not(None),
            AssistanceRequest.created_at >= since,
        )
        .distinct(),
        select(PublicProfile.user_id)
        .join(ForumPost, ForumPost.author_profile_id == PublicProfile.id)
        .where(ForumPost.created_at >= since)
        .distinct(),
        select(PublicProfile.user_id)
        .join(ForumComment, ForumComment.author_profile_id == PublicProfile.id)
        .where(ForumComment.created_at >= since)
        .distinct(),
    ]
    for stmt in queries:
        rows = (await db.execute(stmt)).scalars().all()
        for uid in rows:
            if uid is not None:
                active_ids.add(uid)
    return active_ids


async def compute_policymaker_summary(
    db: AsyncSession,
    *,
    period: str = "all",
) -> PolicymakerAnalyticsSummary:
    """Compute aggregate statistics without accessing diaries, messages, or user PII (FR-141)."""
    settings = get_settings()
    k = settings.K_ANONYMITY_THRESHOLD
    now = datetime.now(UTC)
    cutoff = _period_cutoff(period, now)

    # 1. Approved directory coverage by region (always cumulative infrastructure capacity)
    dir_rows = (
        await db.execute(
            select(ServiceListing.region, func.count(ServiceListing.id))
            .where(ServiceListing.verification_status == "approved")
            .group_by(ServiceListing.region)
        )
    ).all()
    dir_counts = {str(region): int(cnt) for region, cnt in dir_rows}

    org_rows = (
        await db.execute(
            select(
                Organization.region,
                Organization.allows_assistance_requests,
                func.count(Organization.id),
            )
            .where(Organization.verification_status == "approved")
            .group_by(Organization.region, Organization.allows_assistance_requests)
        )
    ).all()
    org_counts_by_region: Counter[str] = Counter()
    verified_organizations = 0
    orgs_accepting_requests = 0
    for reg, allows_req, cnt in org_rows:
        verified_organizations += int(cnt)
        if allows_req:
            orgs_accepting_requests += int(cnt)
        org_counts_by_region[str(reg or "Unspecified")] += int(cnt)

    # 2. Assistance requests (regional + GBV/help category + SLA funnel + timing)
    req_stmt = (
        select(
            Organization.region,
            AssistanceRequest.help_category,
            ServiceListing.category,
            AssistanceRequest.status,
            AssistanceRequest.created_at,
            AssistanceRequest.updated_at,
        )
        .join(Organization, Organization.id == AssistanceRequest.organization_id)
        .outerjoin(ServiceListing, ServiceListing.id == AssistanceRequest.service_listing_id)
    )
    if cutoff is not None:
        req_stmt = req_stmt.where(AssistanceRequest.created_at >= cutoff)
    req_detail_rows = (await db.execute(req_stmt)).all()

    req_counts: Counter[str] = Counter()
    help_category_counts: Counter[str] = Counter()
    req_status_counts: Counter[str] = Counter()
    response_hours: list[float] = []
    req_month_counts: Counter[str] = Counter()

    for reg, help_cat, listing_cat, req_status, created_at, updated_at in req_detail_rows:
        req_counts[str(reg or "Unspecified")] += 1
        resolved_cat = help_cat or listing_cat or "unspecified"
        help_category_counts[str(resolved_cat)] += 1
        req_status_counts[str(req_status)] += 1
        if req_status != "submitted" and updated_at is not None and created_at is not None:
            delta_h = max(0.0, (updated_at - created_at).total_seconds() / 3600.0)
            response_hours.append(delta_h)
        if created_at is not None:
            req_month_counts[created_at.astimezone(UTC).strftime("%Y-%m")] += 1

    total_assistance_requests = len(req_detail_rows)
    acknowledged_count = total_assistance_requests - req_status_counts.get("submitted", 0)
    acknowledged_rate_pct = (
        round((acknowledged_count / total_assistance_requests) * 100.0, 1)
        if total_assistance_requests > 0
        else 0.0
    )
    median_response_hours = round(median(response_hours), 1) if response_hours else None

    # 3. Missing services, accessibility gaps, and regional quality/accessibility averages
    rev_stmt = select(
        Organization.region,
        InstitutionalReview.service_quality_score,
        InstitutionalReview.accessibility_score,
        InstitutionalReview.missing_services,
        InstitutionalReview.accessibility_issues,
    ).join(Organization, Organization.id == InstitutionalReview.organization_id)
    if cutoff is not None:
        rev_stmt = rev_stmt.where(InstitutionalReview.created_at >= cutoff)
    review_rows = (await db.execute(rev_stmt)).all()

    missing_counter: Counter[str] = Counter()
    access_counter: Counter[str] = Counter()
    reg_quality_scores: dict[str, list[int]] = {}
    reg_access_scores: dict[str, list[int]] = {}
    for reg, q_score, a_score, missing_list, access_list in review_rows:
        reg_key = str(reg or "Unspecified")
        reg_quality_scores.setdefault(reg_key, []).append(int(q_score))
        reg_access_scores.setdefault(reg_key, []).append(int(a_score))
        for tag in missing_list or []:
            missing_counter[tag] += 1
        for tag in access_list or []:
            access_counter[tag] += 1

    # 4. Opt-in self-assessment reflection bands
    band_stmt = select(SelfAssessmentRecord.reflection_band, func.count(SelfAssessmentRecord.id))
    if cutoff is not None:
        band_stmt = band_stmt.where(SelfAssessmentRecord.created_at >= cutoff)
    band_rows = (await db.execute(band_stmt.group_by(SelfAssessmentRecord.reflection_band))).all()
    band_counts = {str(band): int(cnt) for band, cnt in band_rows}

    # 5. User adoption, language distribution, verification & safety readiness
    user_rows = (
        await db.execute(
            select(
                UserAccount.id,
                UserAccount.roles,
                UserAccount.is_fayda_verified_dummy,
                UserAccount.preferred_lang,
                UserAccount.camouflage_enabled,
                UserAccount.duress_pin_hash,
                UserAccount.created_at,
            )
        )
    ).all()

    total_registered_users = len(user_rows)
    general_users = 0
    fayda_verified_users = 0
    camouflage_count = 0
    duress_pin_count = 0
    lang_counts: Counter[str] = Counter()
    user_month_counts: Counter[str] = Counter()

    for _, roles, is_fayda, lang, camou, duress_hash, created_at in user_rows:
        role_set = set(roles or [])
        if "verified_organization" not in role_set and "verified_professional" not in role_set:
            general_users += 1
        if is_fayda:
            fayda_verified_users += 1
        if camou:
            camouflage_count += 1
        if duress_hash:
            duress_pin_count += 1
        lang_counts[str(lang or "en")] += 1
        if created_at is not None:
            user_month_counts[created_at.astimezone(UTC).strftime("%Y-%m")] += 1

    engaged_30d = await _collect_engaged_user_ids(db, now - timedelta(days=30))
    engaged_7d = await _collect_engaged_user_ids(db, now - timedelta(days=7))
    engagement_rate_30d_pct = (
        round((len(engaged_30d) / total_registered_users) * 100.0, 1)
        if total_registered_users > 0
        else 0.0
    )

    guest_stmt = select(func.count(AuditEvent.id)).where(AuditEvent.action == "auth.guest_issued")
    if cutoff is not None:
        guest_stmt = guest_stmt.where(AuditEvent.created_at >= cutoff)
    guest_sessions_issued = int((await db.execute(guest_stmt)).scalar() or 0)

    # Professionals by specialty
    prof_rows = (
        await db.execute(
            select(ProfessionalProfile.specialty, func.count(ProfessionalProfile.id))
            .where(ProfessionalProfile.verification_status == "approved")
            .group_by(ProfessionalProfile.specialty)
        )
    ).all()
    prof_specialty_counts = {str(spec): int(cnt) for spec, cnt in prof_rows}
    verified_professionals = sum(prof_specialty_counts.values())

    # Resource bookmark demand by resource category
    res_demand_stmt = select(Resource.category, func.count(ResourceBookmark.id)).join(
        ResourceBookmark, ResourceBookmark.resource_id == Resource.id
    )
    if cutoff is not None:
        res_demand_stmt = res_demand_stmt.where(ResourceBookmark.created_at >= cutoff)
    res_demand_rows = (await db.execute(res_demand_stmt.group_by(Resource.category))).all()
    resource_demand_counts = {str(cat): int(cnt) for cat, cnt in res_demand_rows}

    # 6. Safety events (SOS vs Duress, region, trigger method, status, monthly)
    safety_stmt = select(
        SafetyEvent.id,
        SafetyEvent.event_type,
        SafetyEvent.trigger_method,
        SafetyEvent.status,
        SafetyEvent.region,
        SafetyEvent.created_at,
    )
    if cutoff is not None:
        safety_stmt = safety_stmt.where(SafetyEvent.created_at >= cutoff)
    safety_rows = (await db.execute(safety_stmt)).all()

    safety_type_counts: Counter[str] = Counter()
    trigger_method_counts: Counter[str] = Counter()
    safety_status_counts: Counter[str] = Counter()
    safety_reg_sos: Counter[str] = Counter()
    safety_reg_duress: Counter[str] = Counter()
    sos_month_counts: Counter[str] = Counter()
    duress_month_counts: Counter[str] = Counter()
    safety_event_ids: list[uuid.UUID] = []

    for eid, ev_type, trig_method, ev_status, reg, created_at in safety_rows:
        safety_event_ids.append(eid)
        safety_type_counts[str(ev_type)] += 1
        trigger_method_counts[str(trig_method)] += 1
        safety_status_counts[str(ev_status)] += 1
        reg_key = str(reg or "Unspecified")
        month_key = created_at.astimezone(UTC).strftime("%Y-%m") if created_at else ""
        if ev_type == "duress":
            safety_reg_duress[reg_key] += 1
            if month_key:
                duress_month_counts[month_key] += 1
        else:
            safety_reg_sos[reg_key] += 1
            if month_key:
                sos_month_counts[month_key] += 1

    # Alert deliveries by recipient channel type
    delivery_counts: Counter[str] = Counter()
    if safety_event_ids:
        del_rows = (
            await db.execute(
                select(AlertDelivery.recipient_type, func.count(AlertDelivery.id))
                .where(AlertDelivery.safety_event_id.in_(safety_event_ids))
                .group_by(AlertDelivery.recipient_type)
            )
        ).all()
        for rtype, cnt in del_rows:
            delivery_counts[str(rtype)] += int(cnt)

    # Secondary-disclosure-safe SOS vs Duress regional table
    safety_by_region: list[RegionalSafetyBucket] = []
    for reg_key in sorted(set(safety_reg_sos.keys()) | set(safety_reg_duress.keys())):
        sos_c = safety_reg_sos[reg_key]
        dur_c = safety_reg_duress[reg_key]
        tot_c = sos_c + dur_c
        if 0 < tot_c < k:
            safety_by_region.append(
                RegionalSafetyBucket(
                    region=reg_key,
                    sos_count=None,
                    duress_count=None,
                    total_count=None,
                    suppressed=True,
                )
            )
        else:
            # Hide sub-split if either non-zero sub-bucket < k to prevent differencing.
            split_unsafe = (0 < sos_c < k) or (0 < dur_c < k)
            safety_by_region.append(
                RegionalSafetyBucket(
                    region=reg_key,
                    sos_count=None if split_unsafe else sos_c,
                    duress_count=None if split_unsafe else dur_c,
                    total_count=tot_c,
                    suppressed=split_unsafe,
                )
            )

    # Regional supply vs demand gap + review score summary
    all_regions = sorted(
        set(dir_counts.keys()) | set(org_counts_by_region.keys()) | set(req_counts.keys())
    )
    regional_gap: list[RegionalGapBucket] = []
    for reg_key in all_regions:
        req_c = req_counts[reg_key]
        q_list = reg_quality_scores.get(reg_key, [])
        a_list = reg_access_scores.get(reg_key, [])
        scores_safe = len(q_list) >= k
        regional_gap.append(
            RegionalGapBucket(
                region=reg_key,
                verified_listings=_suppress_opt(dir_counts.get(reg_key, 0), k),
                verified_orgs=_suppress_opt(org_counts_by_region.get(reg_key, 0), k),
                assistance_requests=_suppress_opt(req_c, k),
                avg_quality_score=round(sum(q_list) / len(q_list), 2) if scores_safe else None,
                avg_accessibility_score=(
                    round(sum(a_list) / len(a_list), 2) if scores_safe else None
                ),
                requests_suppressed=(0 < req_c < k),
            )
        )

    # Consultations, group sessions, and walking buddy
    conv_stmt = select(Conversation.created_at).where(
        Conversation.conversation_type.in_(["user_to_professional", "user_to_organization"])
    )
    if cutoff is not None:
        conv_stmt = conv_stmt.where(Conversation.created_at >= cutoff)
    conv_rows = (await db.execute(conv_stmt)).scalars().all()
    conv_month_counts: Counter[str] = Counter()
    for c_at in conv_rows:
        if c_at is not None:
            conv_month_counts[c_at.astimezone(UTC).strftime("%Y-%m")] += 1

    gs_stmt = select(func.count(GroupSession.id))
    wb_stmt = select(func.count(WalkingBuddyMatch.id))
    if cutoff is not None:
        gs_stmt = gs_stmt.where(GroupSession.created_at >= cutoff)
        wb_stmt = wb_stmt.where(WalkingBuddyMatch.created_at >= cutoff)
    group_sessions_total = int((await db.execute(gs_stmt)).scalar() or 0)
    walking_buddy_matches_total = int((await db.execute(wb_stmt)).scalar() or 0)

    monthly_trends = [
        MonthlyTrendPoint(
            month=m_key,
            new_users=_suppress_opt(user_month_counts.get(m_key, 0), k),
            assistance_requests=_suppress_opt(req_month_counts.get(m_key, 0), k),
            sos_events=_suppress_opt(sos_month_counts.get(m_key, 0), k),
            duress_events=_suppress_opt(duress_month_counts.get(m_key, 0), k),
            consultation_chats=_suppress_opt(conv_month_counts.get(m_key, 0), k),
        )
        for m_key in _month_keys(now, months=6)
    ]

    period_labels = {
        "all": f"Cumulative through {now.date().isoformat()}",
        "30d": f"Last 30 days through {now.date().isoformat()}",
        "90d": f"Last 90 days through {now.date().isoformat()}",
        "1y": f"Last 12 months through {now.date().isoformat()}",
    }

    overview = PlatformOverviewMetrics(
        total_registered_users=total_registered_users,
        general_users=general_users,
        fayda_verified_users=fayda_verified_users,
        actively_engaged_users_30d=len(engaged_30d),
        actively_engaged_users_7d=len(engaged_7d),
        engagement_rate_30d_pct=engagement_rate_30d_pct,
        guest_sessions_issued=guest_sessions_issued,
        verified_organizations=verified_organizations,
        organizations_accepting_requests=orgs_accepting_requests,
        verified_professionals=verified_professionals,
        verified_service_listings=sum(dir_counts.values()),
        total_assistance_requests=total_assistance_requests,
        acknowledged_rate_pct=acknowledged_rate_pct,
        median_response_hours=median_response_hours,
        total_safety_events=len(safety_rows),
        total_sos_events=safety_type_counts.get("sos", 0),
        total_duress_events=safety_type_counts.get("duress", 0),
        camouflage_enabled_pct=(
            round((camouflage_count / total_registered_users) * 100.0, 1)
            if total_registered_users > 0
            else 0.0
        ),
        duress_pin_configured_pct=(
            round((duress_pin_count / total_registered_users) * 100.0, 1)
            if total_registered_users > 0
            else 0.0
        ),
        group_sessions_total=group_sessions_total,
        walking_buddy_matches_total=walking_buddy_matches_total,
        consultation_chats_total=len(conv_rows),
    )

    return PolicymakerAnalyticsSummary(
        source=(
            "BRUH-Enat approved service listings, aggregate assistance requests, anonymous "
            "institutional reviews, consent-saved self-assessment bands, safety event counts, "
            "and non-identifying account/activity aggregates"
        ),
        reporting_period=period_labels.get(period, period_labels["all"]),
        period=period,
        suppression_threshold=k,
        limitations=(
            "Counts reflect platform-reported activity only and do not measure total regional "
            f"prevalence. Buckets with fewer than {k} records are suppressed to protect privacy."
        ),
        generated_at=now,
        directory_by_region=_apply_suppression(dir_counts, k),
        assistance_requests_by_region=_apply_suppression(dict(req_counts), k),
        reported_missing_services=_apply_suppression(dict(missing_counter), k),
        reported_accessibility_issues=_apply_suppression(dict(access_counter), k),
        self_assessment_bands=_apply_suppression(band_counts, k),
        platform_overview=overview,
        requests_by_help_category=_apply_suppression(dict(help_category_counts), k),
        assistance_status_funnel=_apply_suppression(dict(req_status_counts), k),
        resource_demand_by_category=_apply_suppression(resource_demand_counts, k),
        safety_by_region=safety_by_region,
        safety_events_by_type=_apply_suppression(dict(safety_type_counts), k),
        safety_trigger_methods=_apply_suppression(dict(trigger_method_counts), k),
        safety_events_by_status=_apply_suppression(dict(safety_status_counts), k),
        alert_deliveries_by_recipient=_apply_suppression(dict(delivery_counts), k),
        regional_supply_vs_demand=regional_gap,
        users_by_language=_apply_suppression(dict(lang_counts), k),
        professionals_by_specialty=_apply_suppression(prof_specialty_counts, k),
        monthly_trends=monthly_trends,
    )
