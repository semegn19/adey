/** Wire types from server/support.mjs. Account auth is defined in auth.ts. */
export type SupportNeed = "legal" | "health" | "emotional" | "protection";
export type SupportScenario = "relationship" | "online" | "workplace";
export type SupportStatus =
  | "received"
  | "acknowledged"
  | "referral_offered"
  | "referral_accepted"
  | "referral_declined";

export interface SupportConfig {
  connected: true;
  demo: true;
  retentionHours: 24;
  authMode: "local" | "sites";
  externalDelivery: false;
}

export interface CreateSupportRequest {
  need: SupportNeed;
  scenario: SupportScenario;
  consent: true;
  synthetic: true;
}

export interface SupportEvent {
  type: SupportStatus;
  /** Unix milliseconds. */
  at: number;
}

export interface SupportRequest {
  id: string;
  status: SupportStatus;
  version: number;
  createdAt: number;
  updatedAt: number;
  expiresAt: number;
  need: SupportNeed;
  scenario: SupportScenario;
  consentVersion: "demo-v1";
  referral: SupportNeed | null;
  events: SupportEvent[];
}

export type ReferralDecision =
  | { action: "accept"; version: number; consent: true }
  | { action: "decline"; version: number; consent?: boolean };

export type PartnerRequestUpdate =
  | { action: "acknowledge"; version: number; referral?: never }
  | { action: "offer"; version: number; referral: SupportNeed };

export interface PartnerInbox {
  requests: SupportRequest[];
  demo: true;
}

export interface DeleteSupportResponse {
  deleted: true;
}

export type SupportErrorCode =
  | "cross_origin_not_allowed"
  | "unavailable"
  | "json_required"
  | "invalid_request"
  | "too_large"
  | "try_later"
  | "reviewer_required"
  | "sign_in_required"
  | "code_required"
  | "not_found"
  | "changed"
  | "consent_required"
  | "invalid_transition"
  | "method_not_allowed";

export interface ApiErrorResponse {
  error: string;
}

export interface SupportErrorResponse extends ApiErrorResponse {
  error: SupportErrorCode;
}

export interface ApiRequestOptions {
  signal?: AbortSignal;
}

/** Hosted reviewer identity comes from the platform, never browser headers. */
export type ReviewerAuth =
  | { mode: "local"; token: string }
  | { mode: "sites"; token?: never };
