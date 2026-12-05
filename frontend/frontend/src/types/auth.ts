/**
 * Next.js account authentication, separate from support-request recovery codes.
 * Backend JWTs are held exclusively server-side and referenced via HttpOnly cookies.
 */
export type SignInRequest =
  | { method: "email"; email: string; password: string; phoneNumber?: never }
  | { method: "phone"; phoneNumber: string; password: string; email?: never };

/** Registration requires a 12-128 character password. Identifiers are unverified. */
export type SignUpRequest = SignInRequest & { displayName?: string };

/** Phone numbers use E.164 format, including the country prefix. */
export interface AuthUser {
  id: string;
  displayName: string | null;
  email: string | null;
  phoneNumber: string | null;
  isGuest: boolean;
  roles: string[];
  publicProfileId: string | null;
  pseudonymHandle: string | null;
  isFaydaVerified: boolean;
  safetyPledgeAcceptedAt: string | null;
  preferredLang: string;
}

export interface AuthSession {
  user: AuthUser;
  /** Unix timestamp in milliseconds, matching the support API convention. */
  expiresAt: number;
}

export interface SafetyPledgeResponse {
  accepted_at: string;
  notice: string;
}

/** POST /api/auth/login: SignInRequest -> AuthSession. */
export type SignInResponse = AuthSession;
/** POST /api/auth/register: SignUpRequest -> AuthSession (HTTP 201). */
export type SignUpResponse = AuthSession;
/** POST /api/auth/guest: -> AuthSession (HTTP 201/200). */
export type GuestSessionResponse = AuthSession;
/** GET /api/auth/me: JSON null when there is no active session. */
export type SessionResponse = AuthSession | null;
/** POST /api/auth/logout: HTTP 204 after server-side session invalidation. */
export type SignOutResponse = void;
