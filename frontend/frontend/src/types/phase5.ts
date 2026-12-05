import type { EducationalItem } from "./phase2";

export interface EvidenceRefItem {
  id: string;
  evidence_type: string;
  original_filename: string;
  created_at: string;
}

export interface VerificationApplicationItem {
  id: string;
  applicant_user_id: string;
  target_type: "professional" | "organization";
  target_id: string;
  status: "pending" | "in_review" | "approved" | "rejected" | "suspended";
  submitted_payload: Record<string, unknown>;
  contact_checked: boolean;
  evidence_checked: boolean;
  decision_notes: string | null;
  reviewed_at: string | null;
  created_at: string;
  evidence_refs: EvidenceRefItem[];
}

export interface FaydaDemoStatusResponse {
  is_fayda_verified_dummy: boolean;
  roles: string[];
  notice: string;
}

export interface AssistanceRequestSummaryItem {
  id: string;
  organization_id: string;
  organization_name: string;
  service_listing_id: string | null;
  help_category?: string | null;
  status: "submitted" | "acknowledged" | "in_progress" | "closed" | string;
  created_at: string;
  updated_at: string;
}

export interface InstitutionSummaryItem {
  organization_id: string;
  name: string;
  org_type: string;
  region: string | null;
  org_role: string;
  allows_assistance_requests: boolean;
}

export interface InstitutionAssistanceRequestItem {
  id: string;
  service_listing_id: string | null;
  help_category?: string | null;
  requester_type: string;
  contact_info: string | null;
  note: string | null;
  status: string;
  created_at: string;
  updated_at: string;
}

export interface PrivateReviewItem {
  id: string;
  organization_id: string;
  service_listing_id: string | null;
  service_quality_score: number;
  accessibility_score: number;
  missing_services: string[];
  accessibility_issues: string[];
  comment_sanitized: string | null;
  escalated_to_admin: boolean;
  institution_response: string | null;
  responded_at: string | null;
  created_at: string;
  privacy_warning: string | null;
}

export interface ModerationCaseItem {
  id: string;
  target_type: string;
  target_id: string;
  status: string;
  priority: string;
  resolution: string | null;
  resolution_notes: string | null;
  resolved_at: string | null;
  created_at: string;
  reports: Array<{
    id: string;
    target_type: string;
    target_id: string;
    reason: string;
    details: string | null;
    created_at: string;
  }>;
  advisory_flags: Array<{
    id: string;
    source: string;
    is_advisory: boolean;
    risk_level: string;
    reason: string;
    created_at: string;
  }>;
}

export type AnalyticsPeriodOption = "all" | "30d" | "90d" | "1y";

export type HelpCategoryOption =
  | "physical_violence"
  | "sexual_violence"
  | "emotional_abuse"
  | "economic_abuse"
  | "digital_tfgbv"
  | "harmful_practices"
  | "legal_aid"
  | "medical_support"
  | "safe_shelter"
  | "psychosocial"
  | "other";

export interface SuppressedBucketItem {
  label: string;
  count: number | null;
  suppressed: boolean;
}

export interface RegionalSafetyBucketItem {
  region: string;
  sos_count: number | null;
  duress_count: number | null;
  total_count: number | null;
  suppressed: boolean;
}

export interface RegionalGapBucketItem {
  region: string;
  verified_listings: number | null;
  verified_orgs: number | null;
  assistance_requests: number | null;
  avg_quality_score?: number | null;
  avg_accessibility_score?: number | null;
  requests_suppressed?: boolean;
}

export interface MonthlyTrendPointItem {
  month: string;
  new_users: number | null;
  assistance_requests: number | null;
  sos_events: number | null;
  duress_events: number | null;
  consultation_chats: number | null;
}

export interface PlatformOverviewMetricsItem {
  total_registered_users: number;
  general_users: number;
  fayda_verified_users: number;
  actively_engaged_users_30d: number;
  actively_engaged_users_7d: number;
  engagement_rate_30d_pct: number;
  guest_sessions_issued: number;
  verified_organizations: number;
  organizations_accepting_requests: number;
  verified_professionals: number;
  verified_service_listings: number;
  total_assistance_requests: number;
  acknowledged_rate_pct: number;
  median_response_hours?: number | null;
  total_safety_events: number;
  total_sos_events: number;
  total_duress_events: number;
  camouflage_enabled_pct: number;
  duress_pin_configured_pct: number;
  group_sessions_total: number;
  walking_buddy_matches_total: number;
  consultation_chats_total: number;
}

export interface PolicymakerAnalyticsSummary {
  source: string;
  reporting_period: string;
  period?: AnalyticsPeriodOption | string;
  suppression_threshold: number;
  limitations: string;
  generated_at: string;
  directory_by_region: SuppressedBucketItem[];
  assistance_requests_by_region: SuppressedBucketItem[];
  reported_missing_services: SuppressedBucketItem[];
  reported_accessibility_issues: SuppressedBucketItem[];
  self_assessment_bands: SuppressedBucketItem[];
  platform_overview?: PlatformOverviewMetricsItem;
  requests_by_help_category?: SuppressedBucketItem[];
  assistance_status_funnel?: SuppressedBucketItem[];
  resource_demand_by_category?: SuppressedBucketItem[];
  safety_by_region?: RegionalSafetyBucketItem[];
  safety_events_by_type?: SuppressedBucketItem[];
  safety_trigger_methods?: SuppressedBucketItem[];
  safety_events_by_status?: SuppressedBucketItem[];
  alert_deliveries_by_recipient?: SuppressedBucketItem[];
  regional_supply_vs_demand?: RegionalGapBucketItem[];
  users_by_language?: SuppressedBucketItem[];
  professionals_by_specialty?: SuppressedBucketItem[];
  monthly_trends?: MonthlyTrendPointItem[];
}

export interface VoiceInterpretResult {
  intent: string;
  target_route: string;
  spoken_guidance: string;
  non_voice_fallback: string;
  language: string;
  audio_retained: boolean;
}

export interface AccountProfileSnapshot {
  account: {
    id: string;
    phone: string | null;
    email: string | null;
    roles: string[];
    is_fayda_verified_dummy: boolean;
    safety_pledge_accepted_at: string | null;
    preferred_lang: string;
    camouflage_enabled: boolean;
    has_duress_pin?: boolean;
    created_at: string;
  };
  publicProfile: {
    id: string;
    pseudonym_handle: string;
    avatar_seed: string;
    bio: string | null;
    verified_professional_specialty: string | null;
    badge_type: string;
    follower_count: number;
  };
}

export interface UserDataExportPayload {
  exported_at: string;
  notice: string;
  account: Record<string, unknown>;
  public_profile: Record<string, unknown> | null;
  consents: Array<Record<string, unknown>>;
  resource_bookmarks_count: number;
  mood_checkins_count: number;
  diary_entries: Array<Record<string, unknown>>;
  trusted_contacts: Array<Record<string, unknown>>;
  assistance_requests: AssistanceRequestSummaryItem[];
}

export type StudioEducationalItem = EducationalItem;

export type OrgTypeOption =
  | "one_stop_centre"
  | "legal_aid"
  | "health_facility"
  | "shelter"
  | "ngo"
  | "police_unit"
  | "other";

export type ListingCategoryOption =
  | "one_stop_centre"
  | "police"
  | "legal"
  | "health"
  | "shelter"
  | "helpline"
  | "psychosocial"
  | "social"
  | "humanitarian"
  | "economic";

export type ResourceCategoryOption =
  | "emergency_contact"
  | "legal"
  | "health"
  | "emotional"
  | "social"
  | "financial"
  | "other";

export type ProSpecialtyOption =
  | "legal"
  | "therapist"
  | "all_round"
  | "financial_advisor"
  | "relationship_advisor"
  | "children_specialist"
  | "tfgbv_advisor"
  | "medical"
  | "psychological"
  | "social_work"
  | "shelter_housing"
  | "other";

export interface InstitutionProfessionalItem {
  id: string;
  user_id: string;
  public_profile_id: string;
  pseudonym_handle: string;
  email: string | null;
  phone: string | null;
  display_name: string;
  specialty: string;
  public_contact: string | null;
  location_text: string | null;
  languages: string[];
  license_number_ref: string | null;
  bio_public: string | null;
  organization_id: string | null;
  organization_name: string | null;
  verification_status: string;
  verified_at: string | null;
  created_at: string;
}


