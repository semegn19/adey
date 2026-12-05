export type SupportedLanguage = "en" | "am" | "om" | "ti" | "so";

export type MoodValue = "radiant" | "good" | "okay" | "low" | "heavy";

export interface LocalizedField {
  text: string;
  requested_lang: string;
  resolved_lang: string;
  is_fallback: boolean;
  translation_reviewed: boolean;
  review_warning: string | null;
}

export interface ConsentPurposeItem {
  purpose: string;
  title: string;
  description: string;
  policy_version: string;
  retention_on_withdrawal: string;
  granted: boolean;
  granted_at: string | null;
  withdrawn_at: string | null;
}

export interface ResourceContact {
  label?: string;
  number?: string;
  [key: string]: unknown;
}

export interface ResourceExternalLink {
  label?: string;
  url?: string;
  [key: string]: unknown;
}

export interface ResourceItem {
  id: string;
  external_ref: string | null;
  category: string;
  title: LocalizedField;
  summary: LocalizedField;
  body: LocalizedField;
  contacts: ResourceContact[];
  external_links: ResourceExternalLink[];
  tags: string[];
  source_provenance: string;
  source_type: string;
  status: string;
  last_verified_at: string | null;
  updated_at: string;
}

export interface EducationalItem {
  id: string;
  author_professional_id: string;
  author_pseudonym: string;
  author_specialty: string;
  organization_id: string | null;
  organization_name: string | null;
  media_type: string;
  title: LocalizedField;
  summary: LocalizedField;
  body: LocalizedField;
  media_url: string | null;
  tags: string[];
  status: string;
  published_at: string | null;
  updated_at: string;
}

export interface ResourcesBundleResponse {
  items: ResourceItem[];
  educational: EducationalItem[];
  bookmarkedIds: string[];
  language: SupportedLanguage;
}

export interface ResourceBookmarkResponse {
  resource_id: string;
  bookmarked: boolean;
}

export interface SelfCareFeedItem {
  id: string;
  item_type: string;
  title: LocalizedField;
  content: LocalizedField;
  duration_minutes: number | null;
  display_order: number;
}

export interface MoodCheckInItem {
  id: string;
  mood: MoodValue;
  note: string | null;
  created_at: string;
}

export interface SelfCareBundleResponse {
  feed: SelfCareFeedItem[];
  latestMood: MoodCheckInItem | null;
  moodHistory: MoodCheckInItem[];
}

export interface AssessmentQuestion {
  id: string;
  category: string;
  domain?: string;
  domain_label?: LocalizedField | null;
  prompt: LocalizedField;
  help_text?: LocalizedField | null;
  quick_checkin?: boolean;
  reverse_scored?: boolean;
}

export interface AssessmentTemplate {
  version: string;
  title: LocalizedField;
  disclaimer: LocalizedField;
  questions: AssessmentQuestion[];
}

export type AssessmentFrequency = "never" | "sometimes" | "often" | "skipped";

export type AssessmentContextRelation = "partner" | "family" | "other" | "unspecified";

export interface AssessmentAnswer {
  question_id: string;
  frequency: AssessmentFrequency;
}

export interface AssessmentRecommendation {
  key: string;
  page: string;
  title: LocalizedField;
  description: LocalizedField;
}

export interface AssessmentEvaluateResponse {
  template_version: string;
  disclaimer: LocalizedField;
  reflection_band: string;
  guidance: LocalizedField;
  support_note: string;
  flagged_domains?: string[];
  critical_trigger?: boolean;
  has_support_network?: boolean | null;
  recommendations?: AssessmentRecommendation[];
  saved: boolean;
  saved_record_id: string | null;
}

export interface SavedAssessmentItem {
  id: string;
  template_version: string;
  reflection_band: string;
  flagged_domains?: string[];
  answers: AssessmentAnswer[];
  created_at: string;
}

export interface AssessmentBundleResponse {
  template: AssessmentTemplate;
  history: SavedAssessmentItem[];
}

export interface RagCitation {
  chunk_id: string;
  source_id: string;
  title: string;
  corpus_tier: string;
  lang: string;
  page_hint: string | null;
  source_url: string | null;
  t4_caution: string | null;
  translation_status: string | null;
}

export interface RagRecommendedAction {
  action_type: "sos" | "helpline" | "directory" | "resource" | "self_care";
  label: string;
  target: string;
  phone: string | null;
  description: string | null;
}

export interface RagCrisisAlert {
  level: "none" | "post_rape_window" | "urgent_medical" | "imminent_danger" | "self_harm";
  banner: string | null;
  helplines: RagRecommendedAction[];
}

export interface RagChatResponse {
  conversation_id: string | null;
  reply: string;
  lang: SupportedLanguage;
  citations: RagCitation[];
  warnings: string[];
  crisis_alert: RagCrisisAlert;
  recommended_actions: RagRecommendedAction[];
  uncertainty_flag: boolean;
  disclaimer: string;
  history_saved: boolean;
  audio_base64?: string | null;
  audio_mime?: string | null;
  audio_tts_available?: boolean;
}

export interface RagTtsResponse {
  audio_base64: string | null;
  audio_mime: string | null;
  audio_tts_available: boolean;
  audio_retained: boolean;
}

export interface RagVoiceResponse extends RagChatResponse {
  transcript: string;
  transcription_ok: boolean;
  audio_retained: boolean;
}

export interface RagConversationSummary {
  id: string;
  title: string;
  lang: string;
  turn_count: number;
  expires_at: string;
  created_at: string;
  updated_at: string;
}

export interface RagMessageItem {
  id: string;
  role: "user" | "assistant";
  content: string;
  citations: RagCitation[];
  warnings: string[];
  uncertainty_flag: boolean;
  created_at: string;
}

export interface RagConversationDetail {
  id: string;
  title: string;
  lang: string;
  turn_count: number;
  expires_at: string;
  messages: RagMessageItem[];
}

export interface RagBundleResponse {
  conversations: RagConversationSummary[];
  activeConversation: RagConversationDetail | null;
}

export interface ServiceListingItem {
  id: string;
  external_ref: string | null;
  organization_id: string | null;
  name: LocalizedField;
  category: string;
  region: string;
  zone: string | null;
  woreda: string | null;
  city: string | null;
  address_text: string | null;
  lat: number | null;
  lng: number | null;
  coordinate_precision: string;
  distance_km: number | null;
  services_summary: string | null;
  website: string | null;
  confidence: string | null;
  phone_numbers: { label?: string; number?: string }[];
  operating_hours: string | null;
  accepts_referrals: boolean;
  availability_verified: boolean;
  accessibility_tags: string[];
  verification_status: string;
  source_provenance: string;
  last_checked_at: string | null;
}

export interface PublicProfessionalItem {
  id: string;
  profile_id: string;
  pseudonym_handle: string;
  display_name: string;
  avatar_seed: string;
  photo_url: string | null;
  specialty: string;
  bio_public: string | null;
  public_contact: string | null;
  location_text: string | null;
  languages: string[];
  organization_id: string | null;
  organization_name: string | null;
  verified_at: string | null;
}

export interface PublicOrganizationItem {
  id: string;
  name: string;
  org_type: string;
  region: string | null;
  zone: string | null;
  woreda: string | null;
  description: LocalizedField;
  services_offered: string[];
  accessibility_tags: string[];
  public_contact_info: Record<string, unknown>;
  allows_assistance_requests: boolean;
  verification_status: string;
  verified_at: string | null;
}

export interface AssistanceRequestResponse {
  id: string;
  organization_id: string;
  service_listing_id: string | null;
  requester_type: string;
  status: string;
  created_at: string;
}

export interface PreferencesResponse {
  language: SupportedLanguage;
  camouflageEnabled: boolean;
}
