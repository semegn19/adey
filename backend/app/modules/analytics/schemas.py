"""Pydantic schemas for Policymaker Aggregate Statistics (F-14)."""

from datetime import datetime

from pydantic import BaseModel, Field


class SuppressedBucket(BaseModel):
    label: str
    count: int | None
    suppressed: bool


class RegionalSafetyBucket(BaseModel):
    region: str
    sos_count: int | None
    duress_count: int | None
    total_count: int | None
    suppressed: bool


class RegionalGapBucket(BaseModel):
    region: str
    verified_listings: int | None
    verified_orgs: int | None
    assistance_requests: int | None
    avg_quality_score: float | None = None
    avg_accessibility_score: float | None = None
    requests_suppressed: bool = False


class MonthlyTrendPoint(BaseModel):
    month: str
    new_users: int | None
    assistance_requests: int | None
    sos_events: int | None
    duress_events: int | None
    consultation_chats: int | None


class PlatformOverviewMetrics(BaseModel):
    total_registered_users: int
    general_users: int
    fayda_verified_users: int
    actively_engaged_users_30d: int
    actively_engaged_users_7d: int
    engagement_rate_30d_pct: float
    guest_sessions_issued: int
    verified_organizations: int
    organizations_accepting_requests: int
    verified_professionals: int
    verified_service_listings: int
    total_assistance_requests: int
    acknowledged_rate_pct: float
    median_response_hours: float | None = None
    total_safety_events: int
    total_sos_events: int
    total_duress_events: int
    camouflage_enabled_pct: float
    duress_pin_configured_pct: float
    group_sessions_total: int
    walking_buddy_matches_total: int
    consultation_chats_total: int


class PolicymakerAnalyticsSummary(BaseModel):
    source: str
    reporting_period: str
    period: str = "all"
    suppression_threshold: int
    limitations: str
    generated_at: datetime
    directory_by_region: list[SuppressedBucket]
    assistance_requests_by_region: list[SuppressedBucket]
    reported_missing_services: list[SuppressedBucket]
    reported_accessibility_issues: list[SuppressedBucket]
    self_assessment_bands: list[SuppressedBucket]
    platform_overview: PlatformOverviewMetrics
    requests_by_help_category: list[SuppressedBucket] = Field(default_factory=list)
    assistance_status_funnel: list[SuppressedBucket] = Field(default_factory=list)
    resource_demand_by_category: list[SuppressedBucket] = Field(default_factory=list)
    safety_by_region: list[RegionalSafetyBucket] = Field(default_factory=list)
    safety_events_by_type: list[SuppressedBucket] = Field(default_factory=list)
    safety_trigger_methods: list[SuppressedBucket] = Field(default_factory=list)
    safety_events_by_status: list[SuppressedBucket] = Field(default_factory=list)
    alert_deliveries_by_recipient: list[SuppressedBucket] = Field(default_factory=list)
    regional_supply_vs_demand: list[RegionalGapBucket] = Field(default_factory=list)
    users_by_language: list[SuppressedBucket] = Field(default_factory=list)
    professionals_by_specialty: list[SuppressedBucket] = Field(default_factory=list)
    monthly_trends: list[MonthlyTrendPoint] = Field(default_factory=list)
