import {
  communitySnapshotSchema,
  directionsResponseSchema,
  placesResponseSchema,
  type CommunitySnapshot,
  type CommunityQuery,
  type CommunityCommand,
  type DirectionsResponse,
} from "../types/community";
import {
  featureStateSchema,
  type FeatureState,
  type FeatureCommand,
} from "../types/features";
import type {
  AuthSession,
  AuthUser,
  SafetyPledgeResponse,
  SessionResponse,
  SignInRequest,
  SignUpRequest,
  SignOutResponse,
} from "../types/auth";
import type {
  AssessmentAnswer,
  AssessmentBundleResponse,
  AssessmentContextRelation,
  AssessmentEvaluateResponse,
  AssistanceRequestResponse,
  ConsentPurposeItem,
  MoodCheckInItem,
  MoodValue,
  PreferencesResponse,
  PublicOrganizationItem,
  PublicProfessionalItem,
  RagBundleResponse,
  RagChatResponse,
  RagTtsResponse,
  RagVoiceResponse,
  ResourceBookmarkResponse,
  ResourceItem,
  ResourcesBundleResponse,
  SelfCareBundleResponse,
  ServiceListingItem,
  SupportedLanguage,
} from "../types/phase2";
import type {
  CircleItem,
  ConversationItem,
  ForumCommentItem,
  ForumPostItem,
  GroupSessionDetail,
  GroupSessionSummary,
  PrivateMessageItem,
  PublicProfileView,
} from "../types/phase3";
import type {
  DiaryEntryItem,
  DiaryExportPayload,
  IncomingTrustedAlertItem,
  LocationShareItem,
  NearbyAlertItem,
  NearbyPresenceItem,
  SafetyEventItem,
  TrustedContactItem,
  WalkingBuddyMatchItem,
  WalkingBuddyRequestItem,
} from "../types/phase4";
import type {
  AccountProfileSnapshot,
  AnalyticsPeriodOption,
  AssistanceRequestSummaryItem,
  EvidenceRefItem,
  FaydaDemoStatusResponse,
  HelpCategoryOption,
  InstitutionAssistanceRequestItem,
  InstitutionProfessionalItem,
  InstitutionSummaryItem,
  ListingCategoryOption,
  ModerationCaseItem,
  OrgTypeOption,
  PolicymakerAnalyticsSummary,
  PrivateReviewItem,
  ProSpecialtyOption,
  ResourceCategoryOption,
  StudioEducationalItem,
  UserDataExportPayload,
  VerificationApplicationItem,
  VoiceInterpretResult,
} from "../types/phase5";
import type {
  ApiRequestOptions,
  CreateSupportRequest,
  DeleteSupportResponse,
  PartnerInbox,
  PartnerRequestUpdate,
  ReferralDecision,
  ReviewerAuth,
  SupportConfig,
  SupportNeed,
  SupportRequest,
  SupportScenario,
  SupportStatus,
} from "../types/api";
import { env, validateApiBaseUrl, validateApiTimeout } from "./env";
import { backendReadiness, BackendReadinessError } from "./backend-readiness";

export class ApiError extends Error {
  constructor(
    public readonly code: string,
    public readonly status: number | null = null,
    public readonly serverMessage?: string,
  ) {
    // Never include a password, recovery code, request body or raw server page.
    super(
      serverMessage ||
        (status === null
          ? `API operation failed (${code}).`
          : `API request failed (${status}: ${code}).`),
    );
    this.name = "ApiError";
  }
}

type Decoder<T> = (value: unknown) => value is T;
const object = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value);
const stringOrNull = (value: unknown): value is string | null =>
  value === null || typeof value === "string";
const timestamp = (value: unknown): value is number =>
  typeof value === "number" && Number.isSafeInteger(value) && value >= 0;
const positiveInteger = (value: unknown): value is number =>
  timestamp(value) && value > 0;
const need = (value: unknown): value is SupportNeed =>
  ["legal", "health", "emotional", "protection"].some((item) => item === value);
const scenario = (value: unknown): value is SupportScenario =>
  ["relationship", "online", "workplace"].some((item) => item === value);
const status = (value: unknown): value is SupportStatus =>
  [
    "received",
    "acknowledged",
    "referral_offered",
    "referral_accepted",
    "referral_declined",
  ].some((item) => item === value);
const booleanValue = (value: unknown): value is boolean =>
  typeof value === "boolean";
const stringArray = (value: unknown): value is string[] =>
  Array.isArray(value) && value.every((item) => typeof item === "string");
const user: Decoder<AuthUser> = (v): v is AuthUser =>
  object(v) &&
  typeof v.id === "string" &&
  v.id.length > 0 &&
  stringOrNull(v.displayName) &&
  stringOrNull(v.email) &&
  stringOrNull(v.phoneNumber) &&
  booleanValue(v.isGuest) &&
  stringArray(v.roles) &&
  stringOrNull(v.publicProfileId) &&
  stringOrNull(v.pseudonymHandle) &&
  booleanValue(v.isFaydaVerified) &&
  stringOrNull(v.safetyPledgeAcceptedAt) &&
  typeof v.preferredLang === "string" &&
  (v.isGuest === true || typeof v.email === "string" || typeof v.phoneNumber === "string");
const safetyPledge: Decoder<SafetyPledgeResponse> = (v): v is SafetyPledgeResponse =>
  object(v) && typeof v.accepted_at === "string" && typeof v.notice === "string";
const session: Decoder<AuthSession> = (v): v is AuthSession =>
  object(v) && user(v.user) && positiveInteger(v.expiresAt);
const nullableSession: Decoder<SessionResponse> = (v): v is SessionResponse =>
  v === null || session(v);
const config: Decoder<SupportConfig> = (v): v is SupportConfig =>
  object(v) &&
  v.connected === true &&
  v.demo === true &&
  v.retentionHours === 24 &&
  (v.authMode === "local" || v.authMode === "sites") &&
  v.externalDelivery === false;
const supportRequest: Decoder<SupportRequest> = (v): v is SupportRequest =>
  object(v) &&
  typeof v.id === "string" &&
  /^[a-f0-9-]{36}$/u.test(v.id) &&
  status(v.status) &&
  positiveInteger(v.version) &&
  timestamp(v.createdAt) &&
  timestamp(v.updatedAt) &&
  timestamp(v.expiresAt) &&
  need(v.need) &&
  scenario(v.scenario) &&
  v.consentVersion === "demo-v1" &&
  (v.referral === null || need(v.referral)) &&
  Array.isArray(v.events) &&
  v.events.every(
    (event) => object(event) && status(event.type) && timestamp(event.at),
  );
const inbox: Decoder<PartnerInbox> = (v): v is PartnerInbox =>
  object(v) &&
  v.demo === true &&
  Array.isArray(v.requests) &&
  v.requests.every(supportRequest);
const deleted: Decoder<DeleteSupportResponse> = (
  v,
): v is DeleteSupportResponse => object(v) && v.deleted === true;
const empty: Decoder<SignOutResponse> = (v): v is SignOutResponse =>
  v === undefined;
const preferencesDecoder: Decoder<PreferencesResponse> = (
  v,
): v is PreferencesResponse =>
  object(v) && typeof v.language === "string" && booleanValue(v.camouflageEnabled);
const consentsListDecoder: Decoder<{ items: ConsentPurposeItem[] }> = (
  v,
): v is { items: ConsentPurposeItem[] } =>
  object(v) && Array.isArray(v.items);
const consentMutationDecoder: Decoder<{
  item: Record<string, unknown>;
  retentionExplanation: string | null;
}> = (v): v is { item: Record<string, unknown>; retentionExplanation: string | null } =>
  object(v) && object(v.item);
const resourcesBundleDecoder: Decoder<ResourcesBundleResponse> = (
  v,
): v is ResourcesBundleResponse =>
  object(v) &&
  Array.isArray(v.items) &&
  Array.isArray(v.educational) &&
  Array.isArray(v.bookmarkedIds);
const bookmarkDecoder: Decoder<ResourceBookmarkResponse> = (
  v,
): v is ResourceBookmarkResponse =>
  object(v) && typeof v.resource_id === "string" && booleanValue(v.bookmarked);
const selfCareBundleDecoder: Decoder<SelfCareBundleResponse> = (
  v,
): v is SelfCareBundleResponse =>
  object(v) && Array.isArray(v.feed) && Array.isArray(v.moodHistory);
const moodCreateDecoder: Decoder<{ checkin: MoodCheckInItem }> = (
  v,
): v is { checkin: MoodCheckInItem } =>
  object(v) && object(v.checkin) && typeof v.checkin.mood === "string";
const assessmentBundleDecoder: Decoder<AssessmentBundleResponse> = (
  v,
): v is AssessmentBundleResponse =>
  object(v) && object(v.template) && Array.isArray(v.history);
const assessmentEvalDecoder: Decoder<AssessmentEvaluateResponse> = (
  v,
): v is AssessmentEvaluateResponse =>
  object(v) && typeof v.reflection_band === "string" && object(v.guidance);
const deletedFlagDecoder: Decoder<{ deleted: boolean }> = (
  v,
): v is { deleted: boolean } => object(v) && v.deleted === true;
const ragBundleDecoder: Decoder<RagBundleResponse> = (
  v,
): v is RagBundleResponse =>
  object(v) && Array.isArray(v.conversations);
const ragChatDecoder: Decoder<RagChatResponse> = (
  v,
): v is RagChatResponse =>
  object(v) && typeof v.reply === "string" && Array.isArray(v.citations);
const ragVoiceDecoder: Decoder<RagVoiceResponse> = (
  v,
): v is RagVoiceResponse =>
  ragChatDecoder(v) &&
  typeof (v as unknown as Record<string, unknown>).transcript === "string" &&
  booleanValue((v as unknown as Record<string, unknown>).transcription_ok);
const ragTtsDecoder: Decoder<RagTtsResponse> = (
  v,
): v is RagTtsResponse =>
  object(v) && booleanValue(v.audio_tts_available) && booleanValue(v.audio_retained);
const directoryListDecoder: Decoder<{ listings: ServiceListingItem[] }> = (
  v,
): v is { listings: ServiceListingItem[] } =>
  object(v) && Array.isArray(v.listings);
const organizationsListDecoder: Decoder<{ organizations: PublicOrganizationItem[] }> = (
  v,
): v is { organizations: PublicOrganizationItem[] } =>
  object(v) && Array.isArray(v.organizations);
const organizationDecoder: Decoder<{ organization: PublicOrganizationItem }> = (
  v,
): v is { organization: PublicOrganizationItem } =>
  object(v) && object(v.organization);
const professionalsListDecoder: Decoder<{ professionals: PublicProfessionalItem[] }> = (
  v,
): v is { professionals: PublicProfessionalItem[] } =>
  object(v) && Array.isArray(v.professionals);
const professionalDecoder: Decoder<{ professional: PublicProfessionalItem }> = (
  v,
): v is { professional: PublicProfessionalItem } =>
  object(v) && object(v.professional);
const assistanceDecoder: Decoder<AssistanceRequestResponse> = (
  v,
): v is AssistanceRequestResponse =>
  object(v) && typeof v.id === "string" && typeof v.status === "string";
const circlesListDecoder: Decoder<{ circles: CircleItem[] }> = (
  v,
): v is { circles: CircleItem[] } => object(v) && Array.isArray(v.circles);
const createdCircleDecoder: Decoder<{ circle: CircleItem }> = (
  v,
): v is { circle: CircleItem } => object(v) && object(v.circle);
const communityFeedDecoder: Decoder<{ posts: ForumPostItem[]; circles: CircleItem[] }> = (
  v,
): v is { posts: ForumPostItem[]; circles: CircleItem[] } =>
  object(v) && Array.isArray(v.posts) && Array.isArray(v.circles);
const recordObjectDecoder: Decoder<Record<string, unknown>> = (
  v,
): v is Record<string, unknown> => object(v);
const postsListDecoder: Decoder<{ posts: ForumPostItem[] }> = (
  v,
): v is { posts: ForumPostItem[] } => object(v) && Array.isArray(v.posts);
const createdPostDecoder: Decoder<{ post: ForumPostItem }> = (
  v,
): v is { post: ForumPostItem } => object(v) && object(v.post);
const commentsListDecoder: Decoder<{ comments: ForumCommentItem[] }> = (
  v,
): v is { comments: ForumCommentItem[] } =>
  object(v) && Array.isArray(v.comments);
const createdCommentDecoder: Decoder<{ comment: ForumCommentItem }> = (
  v,
): v is { comment: ForumCommentItem } => object(v) && object(v.comment);
const postLikeDecoder: Decoder<{ post_id: string; liked: boolean; like_count: number }> = (
  v,
): v is { post_id: string; liked: boolean; like_count: number } =>
  object(v) && typeof v.post_id === "string" && booleanValue(v.liked);
const postSaveDecoder: Decoder<{ post_id: string; saved: boolean }> = (
  v,
): v is { post_id: string; saved: boolean } =>
  object(v) && typeof v.post_id === "string" && booleanValue(v.saved);
const profileDecoder: Decoder<{ profile: PublicProfileView }> = (
  v,
): v is { profile: PublicProfileView } => object(v) && object(v.profile);
const blockResultDecoder: Decoder<{ blocked: boolean }> = (
  v,
): v is { blocked: boolean } => object(v) && booleanValue(v.blocked);
const messagesBundleDecoder: Decoder<{
  conversations: ConversationItem[];
  messages: PrivateMessageItem[];
}> = (v): v is { conversations: ConversationItem[]; messages: PrivateMessageItem[] } =>
  object(v) && Array.isArray(v.conversations) && Array.isArray(v.messages);
const conversationResultDecoder: Decoder<{ conversation: ConversationItem }> = (
  v,
): v is { conversation: ConversationItem } => object(v) && object(v.conversation);
const sentMessageDecoder: Decoder<{ message: PrivateMessageItem }> = (
  v,
): v is { message: PrivateMessageItem } => object(v) && object(v.message);
const leftFlagDecoder: Decoder<{ left: boolean }> = (
  v,
): v is { left: boolean } => object(v) && typeof v.left === "boolean";
const sessionsListDecoder: Decoder<{ sessions: GroupSessionSummary[] }> = (
  v,
): v is { sessions: GroupSessionSummary[] } => object(v) && Array.isArray(v.sessions);
const sessionDetailDecoder: Decoder<{ detail: GroupSessionDetail }> = (
  v,
): v is { detail: GroupSessionDetail } => object(v) && object(v.detail);
const createdSessionDecoder: Decoder<{ session: GroupSessionDetail }> = (
  v,
): v is { session: GroupSessionDetail } => object(v) && object(v.session);
const registrationResultDecoder: Decoder<{
  registration: { session_id: string; status: string };
}> = (v): v is { registration: { session_id: string; status: string } } =>
  object(v) && object(v.registration);
const safetyEventsDecoder: Decoder<{ events: SafetyEventItem[] }> = (
  v,
): v is { events: SafetyEventItem[] } => object(v) && Array.isArray(v.events);
const safetyEventDecoder: Decoder<{ event: SafetyEventItem }> = (
  v,
): v is { event: SafetyEventItem } => object(v) && object(v.event);
const incomingAlertsDecoder: Decoder<{ incomingAlerts: IncomingTrustedAlertItem[] }> = (
  v,
): v is { incomingAlerts: IncomingTrustedAlertItem[] } =>
  object(v) && Array.isArray(v.incomingAlerts);
const nearbyBundleDecoder: Decoder<{
  eligible: boolean;
  presence: NearbyPresenceItem | null;
  alerts: NearbyAlertItem[];
}> = (
  v,
): v is {
  eligible: boolean;
  presence: NearbyPresenceItem | null;
  alerts: NearbyAlertItem[];
} => object(v) && booleanValue(v.eligible) && Array.isArray(v.alerts);
const nearbyPresenceResultDecoder: Decoder<{ presence: NearbyPresenceItem }> = (
  v,
): v is { presence: NearbyPresenceItem } => object(v) && object(v.presence);
const nearbyAlertResultDecoder: Decoder<{ alert: NearbyAlertItem }> = (
  v,
): v is { alert: NearbyAlertItem } => object(v) && object(v.alert);
const duressPinResultDecoder: Decoder<{ updated: boolean }> = (
  v,
): v is { updated: boolean } => object(v) && booleanValue(v.updated);
const diaryListDecoder: Decoder<{ entries: DiaryEntryItem[] }> = (
  v,
): v is { entries: DiaryEntryItem[] } => object(v) && Array.isArray(v.entries);
const diaryExportDecoder: Decoder<{ exportData: DiaryExportPayload }> = (
  v,
): v is { exportData: DiaryExportPayload } => object(v) && object(v.exportData);
const diaryEntryDecoder: Decoder<{ entry: DiaryEntryItem }> = (
  v,
): v is { entry: DiaryEntryItem } => object(v) && object(v.entry);
const contactsListDecoder: Decoder<{ contacts: TrustedContactItem[] }> = (
  v,
): v is { contacts: TrustedContactItem[] } => object(v) && Array.isArray(v.contacts);
const contactItemDecoder: Decoder<{ contact: TrustedContactItem }> = (
  v,
): v is { contact: TrustedContactItem } => object(v) && object(v.contact);
const locationBundleDecoder: Decoder<{
  active: LocationShareItem[];
  incoming: LocationShareItem[];
}> = (v): v is { active: LocationShareItem[]; incoming: LocationShareItem[] } =>
  object(v) && Array.isArray(v.active) && Array.isArray(v.incoming);
const locationShareDecoder: Decoder<{ share: LocationShareItem }> = (
  v,
): v is { share: LocationShareItem } => object(v) && object(v.share);
const stopAllLocationDecoder: Decoder<{ stopped: number }> = (
  v,
): v is { stopped: number } => object(v) && typeof v.stopped === "number";
const walkingBuddyBundleDecoder: Decoder<{
  requests: WalkingBuddyRequestItem[];
  matches: WalkingBuddyMatchItem[];
}> = (v): v is { requests: WalkingBuddyRequestItem[]; matches: WalkingBuddyMatchItem[] } =>
  object(v) && Array.isArray(v.requests) && Array.isArray(v.matches);
const walkingBuddyCandidatesDecoder: Decoder<{
  candidates: WalkingBuddyRequestItem[];
}> = (v): v is { candidates: WalkingBuddyRequestItem[] } =>
  object(v) && Array.isArray(v.candidates);
const walkingBuddyRequestDecoder: Decoder<{ request: WalkingBuddyRequestItem }> = (
  v,
): v is { request: WalkingBuddyRequestItem } => object(v) && object(v.request);
const walkingBuddyMatchDecoder: Decoder<{ match: WalkingBuddyMatchItem }> = (
  v,
): v is { match: WalkingBuddyMatchItem } => object(v) && object(v.match);
const myRequestsDecoder: Decoder<{ requests: AssistanceRequestSummaryItem[] }> = (
  v,
): v is { requests: AssistanceRequestSummaryItem[] } =>
  object(v) && Array.isArray(v.requests);
const accountSnapshotDecoder: Decoder<AccountProfileSnapshot> = (
  v,
): v is AccountProfileSnapshot =>
  object(v) && object(v.account) && object(v.publicProfile);
const accountProfileOnlyDecoder: Decoder<{
  publicProfile: AccountProfileSnapshot["publicProfile"];
}> = (v): v is { publicProfile: AccountProfileSnapshot["publicProfile"] } =>
  object(v) && object(v.publicProfile);
const accountExportDecoder: Decoder<{ exportData: UserDataExportPayload }> = (
  v,
): v is { exportData: UserDataExportPayload } => object(v) && object(v.exportData);
const verificationAppsDecoder: Decoder<{
  applications: VerificationApplicationItem[];
}> = (v): v is { applications: VerificationApplicationItem[] } =>
  object(v) && Array.isArray(v.applications);
const verificationAppDecoder: Decoder<{ application: VerificationApplicationItem }> = (
  v,
): v is { application: VerificationApplicationItem } =>
  object(v) && object(v.application);
const faydaDemoDecoder: Decoder<{ fayda: FaydaDemoStatusResponse }> = (
  v,
): v is { fayda: FaydaDemoStatusResponse } => object(v) && object(v.fayda);
const evidenceUploadDecoder: Decoder<{ evidence: EvidenceRefItem }> = (
  v,
): v is { evidence: EvidenceRefItem } => object(v) && object(v.evidence);
const institutionsListDecoder: Decoder<{ institutions: InstitutionSummaryItem[] }> = (
  v,
): v is { institutions: InstitutionSummaryItem[] } =>
  object(v) && Array.isArray(v.institutions);
const institutionWorkspaceDecoder: Decoder<{
  requests: InstitutionAssistanceRequestItem[];
  reviews: PrivateReviewItem[];
  organization?: PublicOrganizationItem | null;
  listings?: ServiceListingItem[];
  professionals?: InstitutionProfessionalItem[];
  myResources?: ResourceItem[];
}> = (
  v,
): v is {
  requests: InstitutionAssistanceRequestItem[];
  reviews: PrivateReviewItem[];
  organization?: PublicOrganizationItem | null;
  listings?: ServiceListingItem[];
  professionals?: InstitutionProfessionalItem[];
  myResources?: ResourceItem[];
} => object(v) && Array.isArray(v.requests) && Array.isArray(v.reviews);
const institutionProfessionalDecoder: Decoder<{ professional: InstitutionProfessionalItem }> = (
  v,
): v is { professional: InstitutionProfessionalItem } => object(v) && object(v.professional);
const professionalWorkspaceDecoder: Decoder<{
  professional: InstitutionProfessionalItem;
  myEducational: StudioEducationalItem[];
}> = (
  v,
): v is {
  professional: InstitutionProfessionalItem;
  myEducational: StudioEducationalItem[];
} => object(v) && object(v.professional) && Array.isArray(v.myEducational);
const institutionListingDecoder: Decoder<{ listing: ServiceListingItem }> = (
  v,
): v is { listing: ServiceListingItem } => object(v) && object(v.listing);
const institutionResourceDecoder: Decoder<{ resource: ResourceItem }> = (
  v,
): v is { resource: ResourceItem } => object(v) && object(v.resource);
const verifierQueuesDecoder: Decoder<{
  listings: ServiceListingItem[];
  resources: ResourceItem[];
}> = (v): v is { listings: ServiceListingItem[]; resources: ResourceItem[] } =>
  object(v) && Array.isArray(v.listings) && Array.isArray(v.resources);
const institutionRequestDecoder: Decoder<{
  request: InstitutionAssistanceRequestItem;
}> = (v): v is { request: InstitutionAssistanceRequestItem } =>
  object(v) && object(v.request);
const privateReviewDecoder: Decoder<{ review: PrivateReviewItem }> = (
  v,
): v is { review: PrivateReviewItem } => object(v) && object(v.review);
const studioBundleDecoder: Decoder<{
  published: StudioEducationalItem[];
  reviewQueue: StudioEducationalItem[];
}> = (v): v is { published: StudioEducationalItem[]; reviewQueue: StudioEducationalItem[] } =>
  object(v) && Array.isArray(v.published) && Array.isArray(v.reviewQueue);
const studioItemDecoder: Decoder<{ item: StudioEducationalItem }> = (
  v,
): v is { item: StudioEducationalItem } => object(v) && object(v.item);
const moderationBundleDecoder: Decoder<{
  cases: ModerationCaseItem[];
  escalatedReviews: PrivateReviewItem[];
}> = (v): v is { cases: ModerationCaseItem[]; escalatedReviews: PrivateReviewItem[] } =>
  object(v) && Array.isArray(v.cases) && Array.isArray(v.escalatedReviews);
const moderationCaseDecoder: Decoder<{ moderationCase: ModerationCaseItem }> = (
  v,
): v is { moderationCase: ModerationCaseItem } => object(v) && object(v.moderationCase);
const policymakerInsightsDecoder: Decoder<{ summary: PolicymakerAnalyticsSummary }> = (
  v,
): v is { summary: PolicymakerAnalyticsSummary } => object(v) && object(v.summary);
const voiceInterpretDecoder: Decoder<{ result: VoiceInterpretResult }> = (
  v,
): v is { result: VoiceInterpretResult } => object(v) && object(v.result);
const stepUpDecoder: Decoder<{ stepUpToken: string; expiresIn: number }> = (
  v,
): v is { stepUpToken: string; expiresIn: number } =>
  object(v) && typeof v.stepUpToken === "string" && typeof v.expiresIn === "number";
const passwordResetAcceptedDecoder: Decoder<{ status: "accepted"; message: string }> = (
  v,
): v is { status: "accepted"; message: string } =>
  object(v) && v.status === "accepted" && typeof v.message === "string";
const passwordResetConfirmDecoder: Decoder<{ status: "password_updated" }> = (
  v,
): v is { status: "password_updated" } => object(v) && v.status === "password_updated";

function reauthHeaders(
  reauth?: { stepUpToken?: string; currentPassword?: string },
): Record<string, string> | undefined {
  const merged: Record<string, string> = {};
  if (reauth?.stepUpToken) merged["X-Step-Up-Token"] = reauth.stepUpToken;
  if (reauth?.currentPassword) merged["X-Reauth-Password"] = reauth.currentPassword;
  return Object.keys(merged).length > 0 ? merged : undefined;
}

function recoveryHeader(token: string): Record<string, string> {
  if (!/^[a-f0-9]{64}$/u.test(token))
    throw new ApiError("invalid_recovery_code");
  return { Authorization: `Bearer ${token}` };
}

function reviewerHeader(auth: ReviewerAuth): Record<string, string> {
  return auth.mode === "local" ? recoveryHeader(auth.token) : {};
}

export interface ApiClientOptions {
  baseUrl?: string;
  timeoutMs?: number;
  /** Allows isolated tests without changing global fetch or using real accounts. */
  fetch?: typeof globalThis.fetch;
}

/**
 * Stateless: credentials are supplied per call, never saved in browser storage.
 * Cookie auth is same-origin. Serve/proxy /api on the frontend origin; the
 * existing support server rejects cross-origin calls. Support uses /api/proxy.
 */
export function createApiClient(options: ApiClientOptions = {}) {
  const baseUrl = validateApiBaseUrl(options.baseUrl ?? env.apiBaseUrl);
  const timeoutMs = validateApiTimeout(options.timeoutMs ?? env.apiTimeoutMs);
  const fetcher =
    options.fetch ??
    ((...args: Parameters<typeof fetch>) => globalThis.fetch(...args));

  async function waitForBackend(path: string, signal?: AbortSignal) {
    // Logout/quick-lock must not be queued behind server startup. The support
    // prototype is a separate service and does not depend on the FastAPI backend.
    if (typeof window === "undefined" || path.startsWith("proxy/") ||
        path === "auth/logout" || path === "auth/quick-lock") return;
    try {
      await backendReadiness.ensure(signal);
    } catch (error) {
      throw new ApiError(error instanceof BackendReadinessError ? error.code : "backend_unavailable");
    }
  }

  async function request<T>(
    path: string,
    decode: Decoder<T>,
    init: {
      method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
      body?: unknown;
      headers?: Record<string, string>;
      signal?: AbortSignal;
      keepalive?: boolean;
      timeoutMs?: number;
    } = {},
  ): Promise<T> {
    const target = `${baseUrl.replace(/\/$/u, "")}/${path}`;
    if (typeof window !== "undefined") {
      if (
        new URL(target, window.location.origin).origin !==
        window.location.origin
      ) {
        throw new ApiError("cross_origin_not_allowed");
      }
    } else if (baseUrl.startsWith("/")) {
      throw new ApiError("absolute_api_url_required_on_server");
    }
    if (init.signal?.aborted) throw new ApiError("aborted");
    // Startup gets its own bounded wait, before the actual request timeout starts.
    // Only the health probe is retried; application requests are sent once.
    await waitForBackend(path, init.signal);
    if (init.signal?.aborted) throw new ApiError("aborted");
    const controller = new AbortController();
    const abort = () => controller.abort();
    let timedOut = false;
    init.signal?.addEventListener("abort", abort, { once: true });
    const timer = setTimeout(() => {
      timedOut = true;
      controller.abort();
    }, init.timeoutMs ?? timeoutMs);
    try {
      const response = await fetcher(target, {
        method: init.method ?? "GET",
        keepalive: init.keepalive,
        headers: {
          Accept: "application/json",
          ...(init.body === undefined
            ? {}
            : { "Content-Type": "application/json" }),
          ...init.headers,
        },
        body: init.body === undefined ? undefined : JSON.stringify(init.body),
        credentials: "same-origin",
        cache: "no-store",
        redirect: "error",
        referrerPolicy: "no-referrer",
        signal: controller.signal,
      });
      const raw = response.status === 204 ? "" : await response.text();
      let data: unknown;
      if (raw) {
        try {
          data = JSON.parse(raw);
        } catch {
          if (response.ok)
            throw new ApiError("invalid_response", response.status);
        }
      }
      if (!response.ok) {
        if ([502, 503, 504].includes(response.status)) backendReadiness.invalidate();
        const code =
          object(data) &&
          typeof data.error === "string" &&
          /^[a-z][a-z0-9_]{0,79}$/u.test(data.error)
            ? data.error
            : `http_${response.status}`;
        const serverMessage =
          object(data) && typeof data.message === "string" && data.message.trim()
            ? data.message.trim()
            : undefined;
        throw new ApiError(code, response.status, serverMessage);
      }
      if (!decode(data))
        throw new ApiError("invalid_response", response.status);
      return data;
    } catch (error) {
      if (error instanceof ApiError) throw error;
      throw new ApiError(
        timedOut
          ? "timeout"
          : controller.signal.aborted
            ? "aborted"
            : "network_error",
      );
    } finally {
      clearTimeout(timer);
      init.signal?.removeEventListener("abort", abort);
    }
  }

  return {
    community: {
      get(query: CommunityQuery = {}, options: ApiRequestOptions = {}) {
        const params = new URLSearchParams(
          Object.entries(query)
            .filter(([, v]) => v !== undefined)
            .map(([k, v]) => [k, String(v)]),
        );
        return request(
          `community?${params}`,
          (v): v is CommunitySnapshot =>
            communitySnapshotSchema.safeParse(v).success,
          options,
        );
      },
      mutate(
        command: CommunityCommand,
        query: CommunityQuery = {},
        options: ApiRequestOptions & { timeoutMs?: number } = {},
        requestId = crypto.randomUUID(),
      ) {
        const params = new URLSearchParams(
          Object.entries(query)
            .filter(([, v]) => v !== undefined)
            .map(([k, v]) => [k, String(v)]),
        );
        return request(
          `community?${params}`,
          (v): v is CommunitySnapshot =>
            communitySnapshotSchema.safeParse(v).success,
          {
            ...options,
            method: "POST",
            body: { command, requestId },
            keepalive: command.type === "stopSharing",
          },
        );
      },
    },
    places: {
      get(lat: number, lng: number, options: ApiRequestOptions = {}) {
        return request(
          `places?lat=${lat.toFixed(2)}&lng=${lng.toFixed(2)}`,
          (v): v is import("zod").infer<typeof placesResponseSchema> =>
            placesResponseSchema.safeParse(v).success,
          { ...options, timeoutMs: 35000 },
        );
      },
    },
    directions: {
      get(
        from: { lat: number; lng: number },
        to: { lat: number; lng: number },
        mode: "walking" | "driving",
        options: ApiRequestOptions & { timeoutMs?: number } = {},
      ) {
        const params = new URLSearchParams({
          fromLat: from.lat.toFixed(6),
          fromLng: from.lng.toFixed(6),
          toLat: to.lat.toFixed(6),
          toLng: to.lng.toFixed(6),
          mode,
        });
        return request(
          `directions?${params}`,
          (v): v is DirectionsResponse =>
            directionsResponseSchema.safeParse(v).success,
          { ...options, timeoutMs: 15000 },
        );
      },
    },
    features: {
      get(options: ApiRequestOptions = {}) {
        return request(
          "features",
          (v): v is FeatureState => featureStateSchema.safeParse(v).success,
          options,
        );
      },
      mutate(
        command: FeatureCommand,
        version: number,
        requestId: string,
        options: ApiRequestOptions & { timeoutMs?: number } = {},
      ) {
        return request(
          "features",
          (v): v is FeatureState => featureStateSchema.safeParse(v).success,
          {
            ...options,
            method: "POST",
            body: { command, version, requestId, synthetic: true },
          },
        );
      },
    },
    /** Account JWTs are managed exclusively by the server in HttpOnly cookies. */
    auth: {
      startPreview(options: ApiRequestOptions = {}) {
        return request("auth/preview", session, { ...options, method: "POST" });
      },
      startGuest(preferredLang?: string, options: ApiRequestOptions = {}) {
        return request("auth/guest", session, {
          ...options,
          timeoutMs: 60_000,
          method: "POST",
          body: preferredLang ? { preferred_lang: preferredLang } : {},
        });
      },
      signIn(
        input: SignInRequest,
        options: ApiRequestOptions & { timeoutMs?: number } = {},
      ): Promise<AuthSession> {
        if (typeof input.password !== "string" || input.password.length === 0)
          throw new ApiError("password_required");
        let body: SignInRequest;
        if (input.method === "email") {
          const email = input.email.trim();
          if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/u.test(email))
            throw new ApiError("invalid_email");
          body = { method: "email", email, password: input.password };
        } else if (input.method === "phone") {
          const phoneNumber = input.phoneNumber.trim();
          if (!/^\+[1-9]\d{1,14}$/u.test(phoneNumber))
            throw new ApiError("invalid_phone_number");
          body = { method: "phone", phoneNumber, password: input.password };
        } else throw new ApiError("invalid_sign_in_method");
        return request("auth/login", session, {
          ...options,
          timeoutMs: options.timeoutMs ?? 60_000,
          method: "POST",
          body,
        });
      },
      signUp(
        input: SignUpRequest,
        options: ApiRequestOptions & { timeoutMs?: number } = {},
      ): Promise<AuthSession> {
        return request("auth/register", session, {
          ...options,
          timeoutMs: options.timeoutMs ?? 60_000,
          method: "POST",
          body: input,
        });
      },
      getSession(options: ApiRequestOptions = {}) {
        return request("auth/me", nullableSession, { ...options, timeoutMs: 45_000 });
      },
      signOut(options: ApiRequestOptions = {}) {
        return request("auth/logout", empty, { ...options, method: "POST" });
      },
      quickLock(options: ApiRequestOptions = {}) {
        return request("auth/quick-lock", empty, {
          ...options,
          method: "POST",
          keepalive: true,
        });
      },
      acceptSafetyPledge(options: ApiRequestOptions = {}) {
        return request("auth/safety-pledge", safetyPledge, {
          ...options,
          method: "POST",
        });
      },
      requestStepUp(currentPassword: string, options: ApiRequestOptions = {}) {
        return request("auth/step-up", stepUpDecoder, {
          ...options,
          method: "POST",
          body: { currentPassword },
        });
      },
      requestPasswordReset(
        input:
          | { method: "email"; email: string }
          | { method: "phone"; phoneNumber: string }
          | { identifier: string },
        options: ApiRequestOptions = {},
      ) {
        return request("auth/password-reset/request", passwordResetAcceptedDecoder, {
          ...options,
          method: "POST",
          body: input,
        });
      },
      confirmPasswordReset(
        input: { token: string; newPassword: string },
        options: ApiRequestOptions = {},
      ) {
        return request("auth/password-reset/confirm", passwordResetConfirmDecoder, {
          ...options,
          method: "POST",
          body: input,
        });
      },
    },
    /** Existing prototype endpoints; these accept only fictional scenarios. */
    support: {
      getConfig(options: ApiRequestOptions = {}) {
        return request("proxy/support/config", config, options);
      },
      create(
        input: CreateSupportRequest,
        recoveryCode: string,
        options: ApiRequestOptions & { timeoutMs?: number } = {},
      ) {
        if (
          !need(input.need) ||
          !scenario(input.scenario) ||
          input.consent !== true ||
          input.synthetic !== true
        ) {
          throw new ApiError("invalid_request");
        }
        const body = {
          need: input.need,
          scenario: input.scenario,
          consent: input.consent,
          synthetic: input.synthetic,
        };
        return request("proxy/support/requests", supportRequest, {
          ...options,
          method: "POST",
          body,
          headers: recoveryHeader(recoveryCode),
        });
      },
      get(recoveryCode: string, options: ApiRequestOptions = {}) {
        return request("proxy/support/request", supportRequest, {
          ...options,
          headers: recoveryHeader(recoveryCode),
        });
      },
      decide(
        input: ReferralDecision,
        recoveryCode: string,
        options: ApiRequestOptions & { timeoutMs?: number } = {},
      ) {
        if (
          !positiveInteger(input.version) ||
          !["accept", "decline"].includes(input.action) ||
          (input.action === "accept" && input.consent !== true)
        ) {
          throw new ApiError("invalid_request");
        }
        const body = {
          action: input.action,
          version: input.version,
          ...(input.consent === undefined ? {} : { consent: input.consent }),
        };
        return request("proxy/support/request", supportRequest, {
          ...options,
          method: "PATCH",
          body,
          headers: recoveryHeader(recoveryCode),
        });
      },
      delete(recoveryCode: string, options: ApiRequestOptions = {}) {
        return request("proxy/support/request", deleted, {
          ...options,
          method: "DELETE",
          headers: recoveryHeader(recoveryCode),
        });
      },
      getInbox(auth: ReviewerAuth, options: ApiRequestOptions = {}) {
        return request("proxy/support/partner", inbox, {
          ...options,
          headers: reviewerHeader(auth),
        });
      },
      review(
        id: string,
        input: PartnerRequestUpdate,
        auth: ReviewerAuth,
        options: ApiRequestOptions & { timeoutMs?: number } = {},
      ) {
        if (
          !/^[a-f0-9-]{36}$/u.test(id) ||
          !positiveInteger(input.version) ||
          !["acknowledge", "offer"].includes(input.action) ||
          (input.action === "offer" && !need(input.referral))
        ) {
          throw new ApiError("invalid_request");
        }
        const body = {
          action: input.action,
          version: input.version,
          ...(input.action === "offer" ? { referral: input.referral } : {}),
        };
        return request(`proxy/support/partner/${id}`, supportRequest, {
          ...options,
          method: "PATCH",
          body,
          headers: reviewerHeader(auth),
        });
      },
    },
    preferences: {
      get(options: ApiRequestOptions = {}) {
        return request("preferences", preferencesDecoder, options);
      },
      update(
        patch: { language?: SupportedLanguage; camouflageEnabled?: boolean },
        options: ApiRequestOptions & { timeoutMs?: number } = {},
      ) {
        return request("preferences", preferencesDecoder, {
          ...options,
          method: "PATCH",
          body: patch,
        });
      },
    },
    consents: {
      list(options: ApiRequestOptions & { lang?: string } = {}) {
        const { lang, ...reqOpts } = options;
        const qs = lang ? `?lang=${encodeURIComponent(lang)}` : "";
        return request(`consents${qs}`, consentsListDecoder, reqOpts);
      },
      set(
        purpose: string,
        enabled: boolean,
        policyVersion?: string,
        options: ApiRequestOptions & { timeoutMs?: number; lang?: string } = {},
      ) {
        const { lang, ...reqOpts } = options;
        const qs = lang ? `?lang=${encodeURIComponent(lang)}` : "";
        return request(`consents${qs}`, consentMutationDecoder, {
          ...reqOpts,
          method: "POST",
          body: {
            purpose,
            enabled,
            ...(policyVersion ? { policyVersion } : {}),
          },
        });
      },
    },
    resources: {
      list(
        query: { lang?: string; category?: string; q?: string } = {},
        options: ApiRequestOptions & { timeoutMs?: number } = {},
      ) {
        const params = new URLSearchParams();
        if (query.lang) params.set("lang", query.lang);
        if (query.category) params.set("category", query.category);
        if (query.q) params.set("q", query.q);
        const qs = params.toString();
        return request(`resources${qs ? `?${qs}` : ""}`, resourcesBundleDecoder, options);
      },
      toggleBookmark(resourceId: string, options: ApiRequestOptions = {}) {
        return request(`resources/${resourceId}/bookmark`, bookmarkDecoder, {
          ...options,
          method: "POST",
        });
      },
    },
    selfCare: {
      get(lang?: string, options: ApiRequestOptions = {}) {
        const qs = lang ? `?lang=${encodeURIComponent(lang)}` : "";
        return request(`self-care${qs}`, selfCareBundleDecoder, options);
      },
      recordMood(mood: MoodValue, note?: string, options: ApiRequestOptions = {}) {
        return request("self-care", moodCreateDecoder, {
          ...options,
          method: "POST",
          body: { mood, ...(note ? { note } : {}) },
        });
      },
    },
    assessment: {
      get(lang?: string, options: ApiRequestOptions = {}) {
        const qs = lang ? `?lang=${encodeURIComponent(lang)}` : "";
        return request(`assessment${qs}`, assessmentBundleDecoder, options);
      },
      evaluate(
        answers: AssessmentAnswer[],
        save: boolean,
        lang?: string,
        options: ApiRequestOptions & {
          timeoutMs?: number;
          contextRelation?: AssessmentContextRelation;
        } = {},
      ) {
        const qs = lang ? `?lang=${encodeURIComponent(lang)}` : "";
        const { contextRelation, ...reqOptions } = options;
        return request(`assessment${qs}`, assessmentEvalDecoder, {
          ...reqOptions,
          method: "POST",
          body: {
            answers,
            save,
            ...(contextRelation ? { context_relation: contextRelation } : {}),
          },
        });
      },
      deleteHistory(id: string, options: ApiRequestOptions = {}) {
        return request(
          `assessment?id=${encodeURIComponent(id)}`,
          deletedFlagDecoder,
          { ...options, method: "DELETE" },
        );
      },
    },
    ask: {
      list(
        query: { conversationId?: string; fresh?: boolean } = {},
        options: ApiRequestOptions & { timeoutMs?: number } = {},
      ) {
        const params = new URLSearchParams();
        if (query.conversationId) params.set("conversationId", query.conversationId);
        if (query.fresh) params.set("fresh", "1");
        const qs = params.toString();
        return request(`ask${qs ? `?${qs}` : ""}`, ragBundleDecoder, options);
      },
      chat(
        input: {
          message: string;
          conversation_id?: string | null;
          lang?: SupportedLanguage;
          region?: string;
          save_history?: boolean;
          include_audio?: boolean;
        },
        options: ApiRequestOptions & { timeoutMs?: number } = {},
      ) {
        return request("ask", ragChatDecoder, {
          ...options,
          method: "POST",
          body: input,
          timeoutMs: 45_000,
        });
      },
      tts(
        input: { text: string; lang?: SupportedLanguage },
        options: ApiRequestOptions & { timeoutMs?: number } = {},
      ) {
        return request("ask/tts", ragTtsDecoder, {
          ...options,
          method: "POST",
          body: input,
          timeoutMs: 25_000,
        });
      },
      async voice(
        input: {
          audio: Blob;
          filename?: string;
          conversation_id?: string | null;
          lang?: SupportedLanguage;
          save_history?: boolean;
          mic_permission_confirmed: boolean;
          include_audio?: boolean;
        },
        options: ApiRequestOptions & { timeoutMs?: number } = {},
      ): Promise<RagVoiceResponse> {
        const target = `${baseUrl.replace(/\/$/u, "")}/ask/voice`;
        if (typeof window !== "undefined") {
          if (new URL(target, window.location.origin).origin !== window.location.origin) {
            throw new ApiError("cross_origin_not_allowed");
          }
        }
        await waitForBackend("ask/voice", options.signal);
        if (options.signal?.aborted) throw new ApiError("aborted");
        const formData = new FormData();
        formData.append("audio", input.audio, input.filename || "voice.webm");
        if (input.conversation_id) formData.append("conversation_id", input.conversation_id);
        if (input.lang) formData.append("lang", input.lang);
        formData.append("save_history", String(input.save_history ?? true));
        formData.append("mic_permission_confirmed", String(input.mic_permission_confirmed));
        formData.append("include_audio", String(input.include_audio ?? true));

        const controller = new AbortController();
        const abort = () => controller.abort();
        options.signal?.addEventListener("abort", abort, { once: true });
        let timedOut = false;
        const timer = setTimeout(() => {
          timedOut = true;
          controller.abort();
        }, options.timeoutMs ?? 45_000);
        try {
          const response = await fetcher(target, {
            method: "POST",
            body: formData,
            credentials: "same-origin",
            cache: "no-store",
            signal: controller.signal,
          });
          const raw = await response.text();
          let data: unknown;
          try {
            data = raw ? JSON.parse(raw) : undefined;
          } catch {
            data = undefined;
          }
          if (!response.ok) {
            const code =
              object(data) &&
              typeof data.error === "string" &&
              /^[a-z][a-z0-9_]{0,79}$/u.test(data.error)
                ? data.error
                : `http_${response.status}`;
            throw new ApiError(code, response.status);
          }
          if (!ragVoiceDecoder(data)) {
            throw new ApiError("invalid_response", response.status);
          }
          return data;
        } catch (error) {
          if (error instanceof ApiError) throw error;
          throw new ApiError(
            timedOut
              ? "timeout"
              : controller.signal.aborted
                ? "aborted"
                : "network_error",
          );
        } finally {
          clearTimeout(timer);
          options.signal?.removeEventListener("abort", abort);
        }
      },
      clear(conversationId?: string, options: ApiRequestOptions = {}) {
        const qs = conversationId
          ? `?conversationId=${encodeURIComponent(conversationId)}`
          : "";
        return request(`ask${qs}`, deletedFlagDecoder, {
          ...options,
          method: "DELETE",
        });
      },
    },
    directory: {
      list(
        query: {
          region?: string;
          category?: string;
          acceptsReferrals?: boolean;
          lat?: number;
          lng?: number;
          lang?: string;
          limit?: number;
        } = {},
        options: ApiRequestOptions & { timeoutMs?: number } = {},
      ) {
        const params = new URLSearchParams();
        if (query.region) params.set("region", query.region);
        if (query.category) params.set("category", query.category);
        if (query.acceptsReferrals !== undefined) {
          params.set("accepts_referrals", String(query.acceptsReferrals));
        }
        if (query.lat !== undefined) params.set("lat", String(query.lat));
        if (query.lng !== undefined) params.set("lng", String(query.lng));
        if (query.lang) params.set("lang", query.lang);
        if (query.limit !== undefined) params.set("limit", String(query.limit));
        const qs = params.toString();
        return request(`directory${qs ? `?${qs}` : ""}`, directoryListDecoder, options);
      },
      requestAssistance(
        input: {
          organizationId: string;
          serviceListingId?: string | null;
          helpCategory?: HelpCategoryOption | null;
          contactInfo?: string | null;
          note?: string | null;
        },
        options: ApiRequestOptions & { timeoutMs?: number } = {},
      ) {
        return request("directory", assistanceDecoder, {
          ...options,
          method: "POST",
          body: input,
        });
      },
      myRequests(options: ApiRequestOptions = {}) {
        return request("directory?myRequests=1", myRequestsDecoder, options);
      },
      organizations(
        query: { org_type?: string; region?: string; q?: string; lang?: string } = {},
        options: ApiRequestOptions & { timeoutMs?: number } = {},
      ) {
        const params = new URLSearchParams({ organizations: "1" });
        if (query.org_type) params.set("org_type", query.org_type);
        if (query.region) params.set("region", query.region);
        if (query.q) params.set("q", query.q);
        if (query.lang) params.set("lang", query.lang);
        return request(`directory?${params.toString()}`, organizationsListDecoder, options);
      },
      organization(
        orgId: string,
        options: ApiRequestOptions & { lang?: string } = {},
      ) {
        const { lang, ...reqOpts } = options;
        const params = new URLSearchParams({ orgId });
        if (lang) params.set("lang", lang);
        return request(
          `directory?${params.toString()}`,
          organizationDecoder,
          reqOpts,
        );
      },
    },
    professionals: {
      list(
        query: { specialty?: string; q?: string; lang?: string } = {},
        options: ApiRequestOptions & { timeoutMs?: number } = {},
      ) {
        const params = new URLSearchParams();
        if (query.specialty) params.set("specialty", query.specialty);
        if (query.q) params.set("q", query.q);
        if (query.lang) params.set("lang", query.lang);
        const qs = params.toString();
        return request(`professionals${qs ? `?${qs}` : ""}`, professionalsListDecoder, options);
      },
      get(id: string, options: ApiRequestOptions & { lang?: string } = {}) {
        const { lang, ...reqOpts } = options;
        const qs = lang ? `?lang=${encodeURIComponent(lang)}` : "";
        return request(`professionals/${encodeURIComponent(id)}${qs}`, professionalDecoder, reqOpts);
      },
    },
    circles: {
      list(lang?: string, options: ApiRequestOptions = {}) {
        const qs = lang ? `?lang=${encodeURIComponent(lang)}` : "";
        return request(`circles${qs}`, circlesListDecoder, options);
      },
      create(
        input: {
          name: string;
          description?: string;
          membershipPolicy?: "open" | "approval" | "invite";
        },
        options: ApiRequestOptions = {},
      ) {
        return request("circles", createdCircleDecoder, {
          ...options,
          method: "POST",
          body: {
            action: "create",
            name: input.name,
            description: input.description ?? "",
            membershipPolicy: input.membershipPolicy ?? "open",
          },
        });
      },
      join(circleId: string, options: ApiRequestOptions = {}) {
        return request("circles", recordObjectDecoder, {
          ...options,
          method: "POST",
          body: { action: "join", circleId },
        });
      },
      leave(circleId: string, options: ApiRequestOptions = {}) {
        return request("circles", recordObjectDecoder, {
          ...options,
          method: "POST",
          body: { action: "leave", circleId },
        });
      },
      notifications(
        circleId: string,
        notificationsEnabled: boolean,
        digestMode: "instant" | "daily" | "muted" = "instant",
        options: ApiRequestOptions & { timeoutMs?: number } = {},
      ) {
        return request("circles", recordObjectDecoder, {
          ...options,
          method: "POST",
          body: {
            action: "notifications",
            circleId,
            notificationsEnabled,
            digestMode,
          },
        });
      },
      posts(
        circleId: string,
        query: { limit?: number; offset?: number } = {},
        options: ApiRequestOptions & { timeoutMs?: number } = {},
      ) {
        const params = new URLSearchParams();
        if (query.limit) params.set("limit", String(query.limit));
        if (query.offset) params.set("offset", String(query.offset));
        const qs = params.toString();
        return request(
          `circles/${circleId}/posts${qs ? `?${qs}` : ""}`,
          postsListDecoder,
          options,
        );
      },
      createPost(
        circleId: string,
        title: string,
        body: string,
        options: ApiRequestOptions & { timeoutMs?: number } = {},
      ) {
        return request(`circles/${circleId}/posts`, createdPostDecoder, {
          ...options,
          method: "POST",
          body: { title, body },
        });
      },
    },
    posts: {
      list(
        query: { limit?: number; offset?: number; circleId?: string; savedOnly?: boolean } = {},
        options: ApiRequestOptions = {},
      ) {
        const params = new URLSearchParams();
        if (query.limit) params.set("limit", String(query.limit));
        if (query.offset !== undefined) params.set("offset", String(query.offset));
        if (query.circleId) params.set("circleId", query.circleId);
        if (query.savedOnly) params.set("saved", "true");
        const qs = params.toString();
        return request(`posts${qs ? `?${qs}` : ""}`, communityFeedDecoder, options);
      },
      comments(postId: string, options: ApiRequestOptions = {}) {
        return request(`posts/${postId}`, commentsListDecoder, options);
      },
      reply(
        postId: string,
        body: string,
        parentCommentId?: string | null,
        options: ApiRequestOptions & { timeoutMs?: number } = {},
      ) {
        return request(`posts/${postId}`, createdCommentDecoder, {
          ...options,
          method: "POST",
          body: {
            action: "reply",
            body,
            ...(parentCommentId ? { parentCommentId } : {}),
          },
        });
      },
      toggleLike(postId: string, options: ApiRequestOptions = {}) {
        return request(`posts/${postId}`, postLikeDecoder, {
          ...options,
          method: "POST",
          body: { action: "like" },
        });
      },
      toggleSave(postId: string, options: ApiRequestOptions = {}) {
        return request(`posts/${postId}`, postSaveDecoder, {
          ...options,
          method: "POST",
          body: { action: "save" },
        });
      },
      report(
        postId: string,
        input: {
          targetType?: "post" | "comment" | "circle";
          targetId?: string;
          reason:
            | "harassment"
            | "doxxing_pii"
            | "harmful_advice"
            | "self_harm_crisis"
            | "spam"
            | "other";
          details?: string;
        },
        options: ApiRequestOptions & { timeoutMs?: number } = {},
      ) {
        return request(`posts/${postId}`, recordObjectDecoder, {
          ...options,
          method: "POST",
          body: {
            action: "report",
            targetType: input.targetType ?? "post",
            ...(input.targetId ? { targetId: input.targetId } : {}),
            reason: input.reason,
            ...(input.details ? { details: input.details } : {}),
          },
        });
      },
      deletePost(postId: string, options: ApiRequestOptions = {}) {
        return request(`posts/${postId}`, deletedFlagDecoder, {
          ...options,
          method: "DELETE",
        });
      },
      deleteComment(postId: string, commentId: string, options: ApiRequestOptions = {}) {
        return request(
          `posts/${postId}?commentId=${encodeURIComponent(commentId)}`,
          deletedFlagDecoder,
          { ...options, method: "DELETE" },
        );
      },
    },
    profiles: {
      get(profileId: string, options: ApiRequestOptions = {}) {
        return request(`profiles/${profileId}`, profileDecoder, options);
      },
      block(profileId: string, options: ApiRequestOptions = {}) {
        return request(`profiles/${profileId}`, blockResultDecoder, {
          ...options,
          method: "POST",
          body: { action: "block" },
        });
      },
      unblock(profileId: string, options: ApiRequestOptions = {}) {
        return request(`profiles/${profileId}`, blockResultDecoder, {
          ...options,
          method: "POST",
          body: { action: "unblock" },
        });
      },
    },
    messages: {
      list(conversationId?: string, options: ApiRequestOptions = {}) {
        const qs = conversationId
          ? `?conversationId=${encodeURIComponent(conversationId)}`
          : "";
        return request(`messages${qs}`, messagesBundleDecoder, options);
      },
      start(
        targetProfileId: string,
        initialMessage?: string,
        options: ApiRequestOptions & { timeoutMs?: number } = {},
      ) {
        return request("messages", conversationResultDecoder, {
          ...options,
          method: "POST",
          body: {
            action: "start",
            targetProfileId,
            ...(initialMessage ? { initialMessage } : {}),
          },
        });
      },
      startOrganization(
        organizationId: string,
        initialMessage?: string,
        options: ApiRequestOptions & { timeoutMs?: number } = {},
      ) {
        return request("messages", conversationResultDecoder, {
          ...options,
          method: "POST",
          body: {
            action: "start",
            organizationId,
            ...(initialMessage ? { initialMessage } : {}),
          },
        });
      },
      decide(conversationId: string, accept: boolean, options: ApiRequestOptions = {}) {
        return request("messages", conversationResultDecoder, {
          ...options,
          method: "POST",
          body: {
            action: accept ? "accept" : "decline",
            conversationId,
          },
        });
      },
      leave(conversationId: string, options: ApiRequestOptions = {}) {
        return request("messages", leftFlagDecoder, {
          ...options,
          method: "POST",
          body: { action: "leave", conversationId },
        });
      },
      send(conversationId: string, body: string, options: ApiRequestOptions = {}) {
        return request("messages", sentMessageDecoder, {
          ...options,
          method: "POST",
          body: { action: "send", conversationId, body },
        });
      },
      deleteMessage(
        conversationId: string,
        messageId: string,
        options: ApiRequestOptions & { timeoutMs?: number } = {},
      ) {
        return request(
          `messages?conversationId=${encodeURIComponent(conversationId)}&messageId=${encodeURIComponent(messageId)}`,
          deletedFlagDecoder,
          { ...options, method: "DELETE" },
        );
      },
      reportMessage(
        messageId: string,
        reason:
          | "harassment"
          | "doxxing_pii"
          | "harmful_advice"
          | "self_harm_crisis"
          | "spam"
          | "other",
        details?: string,
        options: ApiRequestOptions & { timeoutMs?: number } = {},
      ) {
        return request("messages", recordObjectDecoder, {
          ...options,
          method: "POST",
          body: {
            action: "report",
            messageId,
            reason,
            ...(details ? { details } : {}),
          },
        });
      },
    },
    gatherings: {
      list(lang?: string, options: ApiRequestOptions = {}) {
        const qs = lang ? `?lang=${encodeURIComponent(lang)}` : "";
        return request(`gatherings${qs}`, sessionsListDecoder, options);
      },
      detail(id: string, lang?: string, options: ApiRequestOptions = {}) {
        const params = new URLSearchParams({ id });
        if (lang) params.set("lang", lang);
        return request(`gatherings?${params.toString()}`, sessionDetailDecoder, options);
      },
      register(sessionId: string, options: ApiRequestOptions = {}) {
        return request("gatherings", registrationResultDecoder, {
          ...options,
          method: "POST",
          body: { action: "register", sessionId },
        });
      },
      create(
        input: {
          title: string;
          description?: string;
          scheduledAt: string;
          durationMins?: number;
          meetingUrl: string;
          eligibilityPolicy?: "open_registered" | "approval_required" | "invite_only";
          maxParticipants?: number;
        },
        options: ApiRequestOptions & { timeoutMs?: number } = {},
      ) {
        return request("gatherings", createdSessionDecoder, {
          ...options,
          method: "POST",
          body: { action: "create", ...input },
        });
      },
    },
    safety: {
      list(options: ApiRequestOptions = {}) {
        return request("safety", safetyEventsDecoder, options);
      },
      trigger(
        input: {
          action: "sos" | "duress";
          triggerMethod?: "button" | "voice" | "shake";
          locationSessionId?: string | null;
          note?: string | null;
          notifyNearbyUsers?: boolean;
          nearbyRadiusMeters?: number;
          lat?: number;
          lng?: number;
          region?: string | null;
        },
        options: ApiRequestOptions & { timeoutMs?: number } = {},
      ) {
        return request("safety", safetyEventDecoder, {
          ...options,
          method: "POST",
          body: { triggerMethod: "button", ...input },
        });
      },
      repeat(eventId: string, options: ApiRequestOptions = {}) {
        return request("safety", safetyEventDecoder, {
          ...options,
          method: "POST",
          body: { action: "repeat", eventId },
        });
      },
      incoming(options: ApiRequestOptions = {}) {
        return request("safety?incoming=1", incomingAlertsDecoder, options);
      },
      acknowledge(eventId: string, options: ApiRequestOptions = {}) {
        return request("safety", safetyEventDecoder, {
          ...options,
          method: "POST",
          body: { action: "acknowledge", eventId },
        });
      },
      nearby(options: ApiRequestOptions = {}) {
        return request("safety?nearby=1", nearbyBundleDecoder, options);
      },
      setNearbyPresence(
        input: {
          isAvailable: boolean;
          lat?: number;
          lng?: number;
          radiusMeters?: number;
          durationMinutes?: number;
        },
        options: ApiRequestOptions & { timeoutMs?: number } = {},
      ) {
        return request("safety", nearbyPresenceResultDecoder, {
          ...options,
          method: "POST",
          body: { action: "nearbyPresence", ...input },
        });
      },
      respondNearby(
        deliveryId: string,
        decision: "checking_safely" | "calling_helpline" | "declined",
        agreeLiveDistance = false,
        options: ApiRequestOptions & { timeoutMs?: number } = {},
      ) {
        return request("safety", nearbyAlertResultDecoder, {
          ...options,
          method: "POST",
          body: { action: "nearbyRespond", deliveryId, decision, agreeLiveDistance },
        });
      },
      cancel(eventId: string, duressPin?: string, options: ApiRequestOptions = {}) {
        return request("safety", safetyEventDecoder, {
          ...options,
          method: "POST",
          body: {
            action: "cancel",
            eventId,
            ...(duressPin ? { duressPin } : {}),
          },
        });
      },
      falseAlarm(eventId: string, duressPin?: string, options: ApiRequestOptions = {}) {
        return request("safety", safetyEventDecoder, {
          ...options,
          method: "POST",
          body: {
            action: "false_alarm",
            eventId,
            ...(duressPin ? { duressPin } : {}),
          },
        });
      },
      setDuressPin(
        input: { duressPin: string; currentPassword: string; currentDuressPin?: string },
        options: ApiRequestOptions = {},
      ) {
        return request("safety", duressPinResultDecoder, {
          ...options,
          method: "PUT",
          body: {
            duressPin: input.duressPin,
            currentPassword: input.currentPassword,
            ...(input.currentDuressPin ? { currentDuressPin: input.currentDuressPin } : {}),
          },
        });
      },
      async uploadAudio(
        eventId: string,
        blob: Blob,
        filename = "safety.webm",
        options: ApiRequestOptions & { timeoutMs?: number } = {},
      ) {
        const target = `${baseUrl.replace(/\/$/u, "")}/safety/${encodeURIComponent(eventId)}/audio`;
        if (typeof window !== "undefined") {
          if (new URL(target, window.location.origin).origin !== window.location.origin) {
            throw new ApiError("cross_origin_not_allowed");
          }
        }
        const formData = new FormData();
        formData.append("file", blob, filename);
        const response = await fetcher(target, {
          method: "POST",
          body: formData,
          credentials: "same-origin",
          cache: "no-store",
          signal: options.signal,
        });
        const raw = await response.text();
        let data: unknown;
        try {
          data = raw ? JSON.parse(raw) : undefined;
        } catch {
          data = undefined;
        }
        if (!response.ok) {
          const code =
            object(data) &&
            typeof data.error === "string" &&
            /^[a-z][a-z0-9_]{0,79}$/u.test(data.error)
              ? data.error
              : `http_${response.status}`;
          throw new ApiError(code, response.status);
        }
        if (!safetyEventDecoder(data)) throw new ApiError("invalid_response", response.status);
        return data;
      },
      deleteAudio(eventId: string, options: ApiRequestOptions = {}) {
        return request(`safety/${encodeURIComponent(eventId)}/audio`, deletedFlagDecoder, {
          ...options,
          method: "DELETE",
        });
      },
    },
    diary: {
      list(options: ApiRequestOptions = {}) {
        return request("diary", diaryListDecoder, options);
      },
      exportAll(
        reauth?: { stepUpToken?: string; currentPassword?: string },
        options: ApiRequestOptions = {},
      ) {
        return request("diary?export=1", diaryExportDecoder, {
          ...options,
          headers: reauthHeaders(reauth),
        });
      },
      create(
        input: {
          title: string;
          narrative: string;
          incident_occurred_at?: string | null;
          location_text?: string | null;
          category?: string | null;
          person?: string | null;
          relationship?: string | null;
          witnesses?: string | null;
          impact?: string | null;
          next_steps?: string | null;
          tags?: string[];
        },
        options: ApiRequestOptions & { timeoutMs?: number } = {},
      ) {
        return request("diary", diaryEntryDecoder, {
          ...options,
          method: "POST",
          body: input,
        });
      },
      update(
        id: string,
        input: {
          title: string;
          narrative: string;
          incident_occurred_at?: string | null;
          location_text?: string | null;
          category?: string | null;
          person?: string | null;
          relationship?: string | null;
          witnesses?: string | null;
          impact?: string | null;
          next_steps?: string | null;
          tags?: string[];
        },
        options: ApiRequestOptions & { timeoutMs?: number } = {},
      ) {
        return request("diary", diaryEntryDecoder, {
          ...options,
          method: "PATCH",
          body: { id, ...input },
        });
      },
      remove(id: string, options: ApiRequestOptions = {}) {
        return request(`diary?id=${encodeURIComponent(id)}`, deletedFlagDecoder, {
          ...options,
          method: "DELETE",
        });
      },
      async uploadAudio(
        entryId: string,
        blob: Blob,
        filename = "recording.webm",
        options: ApiRequestOptions & { timeoutMs?: number } = {},
      ) {
        const target = `${baseUrl.replace(/\/$/u, "")}/diary/${encodeURIComponent(entryId)}/audio`;
        if (typeof window !== "undefined") {
          if (new URL(target, window.location.origin).origin !== window.location.origin) {
            throw new ApiError("cross_origin_not_allowed");
          }
        }
        const formData = new FormData();
        formData.append("file", blob, filename);
        const response = await fetcher(target, {
          method: "POST",
          body: formData,
          credentials: "same-origin",
          cache: "no-store",
          signal: options.signal,
        });
        const raw = await response.text();
        let data: unknown;
        try {
          data = raw ? JSON.parse(raw) : undefined;
        } catch {
          data = undefined;
        }
        if (!response.ok) {
          const code =
            object(data) &&
            typeof data.error === "string" &&
            /^[a-z][a-z0-9_]{0,79}$/u.test(data.error)
              ? data.error
              : `http_${response.status}`;
          throw new ApiError(code, response.status);
        }
        if (!diaryEntryDecoder(data)) throw new ApiError("invalid_response", response.status);
        return data;
      },
    },
    contacts: {
      list(options: ApiRequestOptions = {}) {
        return request("contacts", contactsListDecoder, options);
      },
      create(
        input: {
          displayName: string;
          relationshipLabel?: string;
          contactChannel: "sms" | "in_app";
          phone?: string;
          targetProfileId?: string;
        },
        options: ApiRequestOptions & { timeoutMs?: number } = {},
      ) {
        return request("contacts", contactItemDecoder, {
          ...options,
          method: "POST",
          body: { action: "create", ...input },
        });
      },
      confirm(
        contactId: string,
        confirmationCode?: string,
        options: ApiRequestOptions & { timeoutMs?: number } = {},
      ) {
        return request("contacts", contactItemDecoder, {
          ...options,
          method: "POST",
          body: {
            action: "confirm",
            contactId,
            ...(confirmationCode ? { confirmationCode } : {}),
          },
        });
      },
      revoke(contactId: string, options: ApiRequestOptions = {}) {
        return request("contacts", contactItemDecoder, {
          ...options,
          method: "POST",
          body: { action: "revoke", contactId },
        });
      },
    },
    location: {
      list(options: ApiRequestOptions = {}) {
        return request("location", locationBundleDecoder, options);
      },
      start(
        input: {
          purpose?: "trusted_contact" | "walking_buddy" | "sos";
          durationMinutes?: number;
          recipientProfileIds?: string[];
          recipientContactIds?: string[];
        } = {},
        options: ApiRequestOptions & { timeoutMs?: number } = {},
      ) {
        return request("location", locationShareDecoder, {
          ...options,
          method: "POST",
          body: { action: "start", ...input },
        });
      },
      ping(
        sessionId: string,
        lat: number,
        lng: number,
        options: ApiRequestOptions & { timeoutMs?: number } = {},
      ) {
        return request("location", locationShareDecoder, {
          ...options,
          method: "POST",
          body: { action: "ping", sessionId, lat, lng },
        });
      },
      stop(sessionId: string, options: ApiRequestOptions = {}) {
        return request("location", locationShareDecoder, {
          ...options,
          method: "POST",
          body: { action: "stop", sessionId },
        });
      },
      stopAll(options: ApiRequestOptions = {}) {
        return request("location", stopAllLocationDecoder, {
          ...options,
          method: "POST",
          body: { action: "stopAll" },
        });
      },
    },
    walkingBuddy: {
      list(options: ApiRequestOptions = {}) {
        return request("walking-buddy", walkingBuddyBundleDecoder, options);
      },
      candidates(requestId: string, options: ApiRequestOptions = {}) {
        return request(
          `walking-buddy?requestId=${encodeURIComponent(requestId)}`,
          walkingBuddyCandidatesDecoder,
          options,
        );
      },
      createRequest(
        input: {
          originArea: string;
          destinationArea: string;
          departureWindowStart: string;
          departureWindowEnd: string;
          details?: string;
        },
        options: ApiRequestOptions & { timeoutMs?: number } = {},
      ) {
        return request("walking-buddy", walkingBuddyRequestDecoder, {
          ...options,
          method: "POST",
          body: { action: "createRequest", ...input },
        });
      },
      proposeMatch(
        myRequestId: string,
        candidateRequestId: string,
        options: ApiRequestOptions & { timeoutMs?: number } = {},
      ) {
        return request("walking-buddy", walkingBuddyMatchDecoder, {
          ...options,
          method: "POST",
          body: { action: "proposeMatch", myRequestId, candidateRequestId },
        });
      },
      consent(matchId: string, options: ApiRequestOptions = {}) {
        return request("walking-buddy", walkingBuddyMatchDecoder, {
          ...options,
          method: "POST",
          body: { action: "consent", matchId },
        });
      },
      attachLocation(
        matchId: string,
        locationSessionId: string,
        options: ApiRequestOptions & { timeoutMs?: number } = {},
      ) {
        return request("walking-buddy", walkingBuddyMatchDecoder, {
          ...options,
          method: "POST",
          body: { action: "attachLocation", matchId, locationSessionId },
        });
      },
      checkIn(matchId: string, options: ApiRequestOptions = {}) {
        return request("walking-buddy", walkingBuddyMatchDecoder, {
          ...options,
          method: "POST",
          body: { action: "checkIn", matchId },
        });
      },
      cancel(matchId: string, options: ApiRequestOptions = {}) {
        return request("walking-buddy", walkingBuddyMatchDecoder, {
          ...options,
          method: "POST",
          body: { action: "cancel", matchId },
        });
      },
      escalate(matchId: string, options: ApiRequestOptions = {}) {
        return request("walking-buddy", safetyEventDecoder, {
          ...options,
          method: "POST",
          body: { action: "escalate", matchId },
        });
      },
    },
    account: {
      get(options: ApiRequestOptions = {}) {
        return request("account", accountSnapshotDecoder, options);
      },
      exportData(
        reauth?: { stepUpToken?: string; currentPassword?: string },
        options: ApiRequestOptions = {},
      ) {
        return request("account?export=1", accountExportDecoder, {
          ...options,
          headers: reauthHeaders(reauth),
        });
      },
      updatePublicProfile(
        input: {
          pseudonymHandle?: string;
          avatarSeed?: string;
          bio?: string | null;
        },
        options: ApiRequestOptions & { timeoutMs?: number } = {},
      ) {
        return request("account", accountProfileOnlyDecoder, {
          ...options,
          method: "PATCH",
          body: input,
        });
      },
      deleteAccount(currentPassword: string, options: ApiRequestOptions = {}) {
        return request("account", deletedFlagDecoder, {
          ...options,
          method: "DELETE",
          body: { currentPassword },
        });
      },
    },
    verification: {
      myApplications(options: ApiRequestOptions = {}) {
        return request("verification", verificationAppsDecoder, options);
      },
      verifierQueue(options: ApiRequestOptions = {}) {
        return request("verification?queue=1", verificationAppsDecoder, options);
      },
      toggleFaydaDemo(verified = true, options: ApiRequestOptions = {}) {
        return request("verification", faydaDemoDecoder, {
          ...options,
          method: "POST",
          body: { action: "faydaDemo", verified },
        });
      },
      applyProfessional(
        input: {
          specialty:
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
          organizationId?: string | null;
          displayName?: string | null;
          publicContact?: string | null;
          locationText?: string | null;
          languages?: string[];
          licenseNumberRef?: string | null;
          bioPublic?: string | null;
          verificationContactNotes: string;
        },
        options: ApiRequestOptions & { timeoutMs?: number } = {},
      ) {
        return request("verification", verificationAppDecoder, {
          ...options,
          method: "POST",
          body: { action: "applyProfessional", ...input },
        });
      },
      applyOrganization(
        input: {
          name: string;
          orgType:
            | "one_stop_centre"
            | "legal_aid"
            | "health_facility"
            | "shelter"
            | "ngo"
            | "police_unit"
            | "other";
          region: string;
          zone?: string | null;
          woreda?: string | null;
          publicContactInfo?: Record<string, unknown>;
          verificationContactNotes: string;
        },
        options: ApiRequestOptions & { timeoutMs?: number } = {},
      ) {
        return request("verification", verificationAppDecoder, {
          ...options,
          method: "POST",
          body: { action: "applyOrganization", ...input },
        });
      },
      review(
        applicationId: string,
        input: {
          decision: "in_review" | "approved" | "rejected" | "suspended";
          contactChecked?: boolean;
          evidenceChecked?: boolean;
          decisionNotes?: string | null;
        },
        options: ApiRequestOptions & { timeoutMs?: number } = {},
      ) {
        return request("verification", verificationAppDecoder, {
          ...options,
          method: "POST",
          body: { action: "review", applicationId, ...input },
        });
      },
      async uploadEvidence(
        applicationId: string,
        file: File,
        evidenceType = "credential",
        options: ApiRequestOptions & { timeoutMs?: number } = {},
      ) {
        const target = `${baseUrl.replace(/\/$/u, "")}/verification/${encodeURIComponent(applicationId)}/evidence`;
        if (typeof window !== "undefined") {
          if (new URL(target, window.location.origin).origin !== window.location.origin) {
            throw new ApiError("cross_origin_not_allowed");
          }
        }
        const formData = new FormData();
        formData.append("evidenceType", evidenceType);
        formData.append("file", file, file.name || "evidence.pdf");
        const response = await fetcher(target, {
          method: "POST",
          body: formData,
          credentials: "same-origin",
          cache: "no-store",
          signal: options.signal,
        });
        const raw = await response.text();
        let data: unknown;
        try {
          data = raw ? JSON.parse(raw) : undefined;
        } catch {
          data = undefined;
        }
        if (!response.ok) {
          const code =
            object(data) &&
            typeof data.error === "string" &&
            /^[a-z][a-z0-9_]{0,79}$/u.test(data.error)
              ? data.error
              : `http_${response.status}`;
          throw new ApiError(code, response.status);
        }
        if (!evidenceUploadDecoder(data)) throw new ApiError("invalid_response", response.status);
        return data;
      },
    },
    institutions: {
      myOrganizations(options: ApiRequestOptions = {}) {
        return request("institutions", institutionsListDecoder, options);
      },
      workspace(orgId: string, options: ApiRequestOptions = {}) {
        return request(
          `institutions?orgId=${encodeURIComponent(orgId)}`,
          institutionWorkspaceDecoder,
          options,
        );
      },
      submitReview(
        input: {
          orgId: string;
          serviceListingId?: string | null;
          serviceQualityScore: number;
          accessibilityScore: number;
          missingServices?: string[];
          accessibilityIssues?: string[];
          comment?: string | null;
          escalateToAdmin?: boolean;
        },
        options: ApiRequestOptions & { timeoutMs?: number } = {},
      ) {
        return request("institutions", privateReviewDecoder, {
          ...options,
          method: "POST",
          body: { action: "submitReview", ...input },
        });
      },
      updateRequestStatus(
        orgId: string,
        requestId: string,
        status: "submitted" | "acknowledged" | "in_progress" | "closed",
        options: ApiRequestOptions & { timeoutMs?: number } = {},
      ) {
        return request("institutions", institutionRequestDecoder, {
          ...options,
          method: "POST",
          body: { action: "updateRequest", orgId, requestId, status },
        });
      },
      replyReview(
        orgId: string,
        reviewId: string,
        institutionResponse: string,
        options: ApiRequestOptions & { timeoutMs?: number } = {},
      ) {
        return request("institutions", privateReviewDecoder, {
          ...options,
          method: "POST",
          body: { action: "replyReview", orgId, reviewId, institutionResponse },
        });
      },
      updateListing(
        input: {
          orgId: string;
          listingId: string;
          operatingHours?: string | null;
          acceptsReferrals?: boolean;
        },
        options: ApiRequestOptions & { timeoutMs?: number } = {},
      ) {
        return request("institutions", institutionListingDecoder, {
          ...options,
          method: "POST",
          body: { action: "updateListing", ...input },
        });
      },
      submitListing(
        input: {
          orgId?: string | null;
          name: string;
          category: ListingCategoryOption;
          region: string;
          zone?: string | null;
          woreda?: string | null;
          addressText?: string | null;
          phoneNumbers?: Array<{ label: string; number: string }>;
          operatingHours?: string | null;
          accessibilityTags?: string[];
          sourceProvenance: string;
        },
        options: ApiRequestOptions & { timeoutMs?: number } = {},
      ) {
        return request("institutions", institutionListingDecoder, {
          ...options,
          method: "POST",
          body: { action: "submitListing", ...input },
        });
      },
      verifierQueues(options: ApiRequestOptions = {}) {
        return request("institutions?mode=verifierQueues", verifierQueuesDecoder, options);
      },
      reviewListing(
        input: {
          listingId: string;
          verificationStatus: "pending" | "approved" | "rejected" | "suspended";
          acceptsReferrals?: boolean;
          availabilityVerified?: boolean;
        },
        options: ApiRequestOptions & { timeoutMs?: number } = {},
      ) {
        return request("institutions", institutionListingDecoder, {
          ...options,
          method: "POST",
          body: { action: "reviewListing", ...input },
        });
      },
      submitResource(
        input: {
          category: ResourceCategoryOption;
          title: string;
          summary: string;
          body: string;
          contactLabel?: string | null;
          contactNumber?: string | null;
          externalUrl?: string | null;
          tags?: string[];
          sourceProvenance: string;
        },
        options: ApiRequestOptions & { timeoutMs?: number } = {},
      ) {
        return request("institutions", institutionResourceDecoder, {
          ...options,
          method: "POST",
          body: { action: "submitResource", ...input },
        });
      },
      reviewResource(
        input: {
          resourceId: string;
          decision: "approved" | "needs_correction" | "withdrawn";
          notes?: string | null;
        },
        options: ApiRequestOptions & { timeoutMs?: number } = {},
      ) {
        return request("institutions", institutionResourceDecoder, {
          ...options,
          method: "POST",
          body: { action: "reviewResource", ...input },
        });
      },
      studioList(options: ApiRequestOptions = {}) {
        return request("institutions?mode=studio", studioBundleDecoder, options);
      },
      createEducational(
        input: {
          mediaType?: "article" | "blog" | "video_link" | "guide";
          title: string;
          summary: string;
          body: string;
          mediaUrl?: string | null;
          tags?: string[];
        },
        options: ApiRequestOptions & { timeoutMs?: number } = {},
      ) {
        return request("institutions", studioItemDecoder, {
          ...options,
          method: "POST",
          body: { action: "createEducational", ...input },
        });
      },
      reviewEducational(
        contentId: string,
        decision: "approved" | "needs_correction" | "unpublished",
        notes?: string | null,
        options: ApiRequestOptions & { timeoutMs?: number } = {},
      ) {
        return request("institutions", studioItemDecoder, {
          ...options,
          method: "POST",
          body: {
            action: "reviewEducational",
            contentId,
            decision,
            ...(notes ? { notes } : {}),
          },
        });
      },
      updateEducational(
        input: {
          contentId: string;
          title?: string;
          summary?: string;
          body?: string;
          mediaUrl?: string | null;
          tags?: string[];
          unpublish?: boolean;
        },
        options: ApiRequestOptions & { timeoutMs?: number } = {},
      ) {
        return request("institutions", studioItemDecoder, {
          ...options,
          method: "POST",
          body: { action: "updateEducational", ...input },
        });
      },
      updateOrgProfile(
        input: {
          orgId: string;
          name?: string;
          orgType?: OrgTypeOption;
          region?: string;
          zone?: string | null;
          woreda?: string | null;
          descriptionEn?: string | null;
          servicesOffered?: string[];
          accessibilityTags?: string[];
          publicContactInfo?: Record<string, unknown>;
          allowsAssistanceRequests?: boolean;
        },
        options: ApiRequestOptions & { timeoutMs?: number } = {},
      ) {
        return request("institutions", organizationDecoder, {
          ...options,
          method: "POST",
          body: { action: "updateOrgProfile", ...input },
        });
      },
      registerProfessional(
        input: {
          orgId: string;
          email?: string | null;
          phone?: string | null;
          password: string;
          displayName: string;
          pseudonymHandle?: string | null;
          specialty: ProSpecialtyOption;
          licenseNumberRef?: string | null;
          publicContact?: string | null;
          locationText?: string | null;
          languages?: string[];
          bioPublic?: string | null;
        },
        options: ApiRequestOptions & { timeoutMs?: number } = {},
      ) {
        return request("institutions", institutionProfessionalDecoder, {
          ...options,
          method: "POST",
          body: { action: "registerProfessional", ...input },
        });
      },
      professionalWorkspace(options: ApiRequestOptions = {}) {
        return request("institutions?mode=professionalMe", professionalWorkspaceDecoder, options);
      },
      updateProfessionalProfile(
        input: {
          displayName?: string;
          pseudonymHandle?: string;
          specialty?: ProSpecialtyOption;
          publicContact?: string | null;
          locationText?: string | null;
          languages?: string[];
          licenseNumberRef?: string | null;
          bioPublic?: string | null;
        },
        options: ApiRequestOptions & { timeoutMs?: number } = {},
      ) {
        return request("institutions", institutionProfessionalDecoder, {
          ...options,
          method: "POST",
          body: { action: "updateProfessionalProfile", ...input },
        });
      },
    },
    moderation: {
      list(options: ApiRequestOptions = {}) {
        return request("moderation", moderationBundleDecoder, options);
      },
      resolve(
        caseId: string,
        input: {
          resolution: "no_action" | "hide_content" | "warn" | "suspend_7d" | "ban";
          applyStrike?: boolean;
          resolutionNotes?: string | null;
        },
        options: ApiRequestOptions & { timeoutMs?: number } = {},
      ) {
        return request("moderation", moderationCaseDecoder, {
          ...options,
          method: "POST",
          body: { caseId, ...input },
        });
      },
    },
    insights: {
      get(
        periodOrOptions: AnalyticsPeriodOption | ApiRequestOptions = "all",
        maybeOptions: ApiRequestOptions = {},
      ) {
        const period = typeof periodOrOptions === "string" ? periodOrOptions : "all";
        const options = typeof periodOrOptions === "string" ? maybeOptions : periodOrOptions;
        return request(
          `insights?period=${encodeURIComponent(period)}`,
          policymakerInsightsDecoder,
          options,
        );
      },
    },
    voice: {
      interpret(
        input: {
          transcript: string;
          language?: SupportedLanguage;
          micPermissionConfirmed: boolean;
        },
        options: ApiRequestOptions & { timeoutMs?: number } = {},
      ) {
        return request("voice", voiceInterpretDecoder, {
          ...options,
          method: "POST",
          body: input,
        });
      },
    },
  };
}

export const apiClient = createApiClient();
