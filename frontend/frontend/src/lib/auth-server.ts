import "server-only";
import { logServerFailure } from "./server-diagnostics";
import { randomUUID } from "node:crypto";
import { SignJWT, jwtVerify, errors } from "jose";
import { NextRequest, NextResponse } from "next/server";
import {
  authDatabase,
  bffSessionToAuthUser,
  decryptSecret,
  deleteBffSession,
  encryptSecret,
  getBffSession,
  publicUser,
  saveBffSession,
  signingKey,
  updateBffSessionTokens,
  type AccountRow,
  type BffSessionRow,
} from "./auth-store";
import {
  BackendError,
  backendFetch,
  backendRawFetch,
  type BackendGuestResponse,
  type BackendPrivateAccountResponse,
  type BackendTokenPairResponse,
} from "./backend-client";
import type { AuthSession, SignInRequest, SignUpRequest } from "../types/auth";

const USER_SESSION_SECONDS = 14 * 86_400;
const GUEST_SESSION_SECONDS = 7 * 86_400;
const ISSUER = "adey-auth",
  AUDIENCE = "adey-web";

export const sessionCookieName = () =>
  process.env.NODE_ENV === "production"
    ? "__Host-adey_session"
    : "adey_session";

const cookieOptions = () => ({
  httpOnly: true,
  secure: process.env.NODE_ENV === "production",
  sameSite: "lax" as const,
  path: "/",
});

export class AuthError extends Error {
  constructor(
    public readonly code: string,
    public readonly status: number,
    public readonly retryAfter?: string,
  ) {
    super(code);
  }
}

export function privateResponse<T>(body: T, status = 200): NextResponse<T> {
  const response = NextResponse.json(body, { status });
  return noStore(response);
}

export function noStore<T extends Response>(response: T): T {
  response.headers.set("Cache-Control", "private, no-store, max-age=0");
  response.headers.set("Pragma", "no-cache");
  response.headers.set("Vary", "Cookie");
  response.headers.set("X-Content-Type-Options", "nosniff");
  response.headers.set("Referrer-Policy", "no-referrer");
  return response;
}

export function clearSessionCookie(response: NextResponse): NextResponse {
  response.cookies.set(sessionCookieName(), "", {
    ...cookieOptions(),
    maxAge: 0,
    expires: new Date(0),
  });
  return response;
}

/** Check Origin on all mutations, including login, registration and logout. */
export function assertSameOrigin(request: NextRequest): void {
  const expected =
    process.env.ADEY_APP_ORIGIN ||
    `${request.nextUrl.protocol}//${request.headers.get("host") || request.nextUrl.host}`;
  if (
    request.headers.get("origin") !== new URL(expected).origin ||
    request.headers.get("sec-fetch-site") === "cross-site"
  ) {
    throw new AuthError("cross_origin_not_allowed", 403);
  }
}

export function forwardIpHeaders(request: NextRequest): Record<string, string> {
  const xff = request.headers.get("x-forwarded-for");
  if (xff) return { "X-Forwarded-For": xff };
  const realIp = request.headers.get("x-real-ip");
  if (realIp) return { "X-Forwarded-For": realIp };
  return {};
}

export function clientRateLimitIp(request: NextRequest): string {
  const xff = request.headers.get("x-forwarded-for")?.split(",")[0]?.trim();
  if (xff) return xff;
  const realIp = request.headers.get("x-real-ip")?.trim();
  return realIp || "loopback";
}

export function forwardReauthHeaders(
  request: NextRequest,
): Record<string, string> {
  const headers: Record<string, string> = {};
  const stepUp = request.headers.get("x-step-up-token")?.trim();
  if (stepUp) headers["X-Step-Up-Token"] = stepUp;
  const reauthPassword = request.headers.get("x-reauth-password");
  if (reauthPassword) headers["X-Reauth-Password"] = reauthPassword;
  return headers;
}

export async function readBoundedBody(
  request: Pick<Request, "body">,
  maximum = 8192,
): Promise<Uint8Array> {
  const reader = request.body?.getReader();
  if (!reader) return new Uint8Array();
  const chunks: Uint8Array[] = [];
  let size = 0;
  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      size += value.length;
      if (size > maximum) {
        await reader.cancel();
        throw new AuthError("too_large", 413);
      }
      chunks.push(value);
    }
  } finally {
    reader.releaseLock();
  }
  const bytes = new Uint8Array(size);
  let offset = 0;
  for (const chunk of chunks) {
    bytes.set(chunk, offset);
    offset += chunk.length;
  }
  return bytes;
}

export async function readCredentials(
  request: NextRequest,
  registering = false,
): Promise<SignUpRequest> {
  if (
    request.headers.get("content-type")?.split(";")[0].trim() !==
    "application/json"
  ) {
    throw new AuthError("json_required", 415);
  }
  let value: unknown;
  const bytes = await readBoundedBody(request);
  try {
    value = JSON.parse(new TextDecoder().decode(bytes));
  } catch {
    throw new AuthError("invalid_request", 400);
  }
  if (!value || typeof value !== "object" || Array.isArray(value)) {
    throw new AuthError("invalid_request", 400);
  }
  const data = value as Record<string, unknown>;
  const allowed = [
    "method",
    "password",
    data.method === "email" ? "email" : "phoneNumber",
    ...(registering ? ["displayName"] : []),
  ];
  if (
    Object.keys(data).some((key) => !allowed.includes(key)) ||
    typeof data.password !== "string" ||
    data.password.length > 128 ||
    data.password.length < (registering ? 12 : 1)
  ) {
    throw new AuthError(
      registering ? "invalid_registration" : "invalid_request",
      400,
    );
  }
  let credentials: SignInRequest;
  if (data.method === "email" && typeof data.email === "string") {
    const email = data.email.trim().toLowerCase();
    if (email.length > 254 || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/u.test(email)) {
      throw new AuthError("invalid_email", 400);
    }
    credentials = { method: "email", email, password: data.password };
  } else if (data.method === "phone" && typeof data.phoneNumber === "string") {
    const phoneNumber = data.phoneNumber.trim();
    if (!/^\+[1-9]\d{1,14}$/u.test(phoneNumber)) {
      throw new AuthError("invalid_phone_number", 400);
    }
    credentials = { method: "phone", phoneNumber, password: data.password };
  } else {
    throw new AuthError("invalid_request", 400);
  }
  if (
    data.displayName !== undefined &&
    (typeof data.displayName !== "string" ||
      data.displayName.trim().length > 80)
  ) {
    throw new AuthError("invalid_registration", 400);
  }
  return {
    ...credentials,
    ...(typeof data.displayName === "string"
      ? { displayName: data.displayName.trim() }
      : {}),
  };
}

async function refreshBffSessionRow(
  row: BffSessionRow,
  ipHeaders: Record<string, string> = {},
): Promise<BffSessionRow | null> {
  if (row.subject_type !== "user" || !row.refresh_token_enc) return row;
  // An advisory lock coordinates rotation across Vercel function instances.
  return authDatabase().transaction(async () => {
    const latest = await getBffSession(row.id, row.user_id);
    if (!latest) return null;
    if (latest.access_token_enc !== row.access_token_enc) return latest;
    try {
      const rawRefresh = decryptSecret(latest.refresh_token_enc!);
      const rotated = await backendFetch<BackendTokenPairResponse>(
        "auth/refresh",
        {
          method: "POST",
          body: { refresh_token: rawRefresh },
          headers: ipHeaders,
        },
      );
      await updateBffSessionTokens(
        row.id,
        encryptSecret(rotated.access_token),
        encryptSecret(rotated.refresh_token),
        Date.now() + rotated.expires_in * 1000,
        JSON.stringify(rotated.roles),
      );
      return (await getBffSession(row.id, row.user_id)) ?? null;
    } catch (error) {
      if (
        error instanceof BackendError &&
        (error.status === 401 || error.status === 403)
      ) {
        await deleteBffSession(row.id);
        return null;
      }
      // A network failure does not revoke a valid session. Storage failures propagate.
      if (error instanceof BackendError) return latest;
      throw error;
    }
  }, `bff-refresh:${row.id}`);
}

export async function authenticatedSession(
  request: NextRequest,
): Promise<{ session: AuthSession; id: string; bff?: BffSessionRow } | null> {
  const token = request.cookies.get(sessionCookieName())?.value;
  if (!token || token.length > 4096) return null;
  const key = signingKey();
  let payload;
  try {
    ({ payload } = await jwtVerify(token, key, {
      algorithms: ["HS256"],
      issuer: ISSUER,
      audience: AUDIENCE,
      typ: "JWT",
      requiredClaims: ["sub", "jti", "iat", "exp"],
      maxTokenAge: USER_SESSION_SECONDS,
    }));
  } catch (error) {
    if (error instanceof errors.JOSEError) return null;
    throw error;
  }
  if (
    typeof payload.sub !== "string" ||
    typeof payload.jti !== "string" ||
    typeof payload.exp !== "number"
  ) {
    return null;
  }

  let bff = await getBffSession(payload.jti, payload.sub);
  if (bff) {
    if (bff.expires_at !== payload.exp * 1000) return null;
    if (
      bff.subject_type === "user" &&
      Date.now() >= bff.access_expires_at - 60_000
    ) {
      bff =
        (await refreshBffSessionRow(bff, forwardIpHeaders(request))) ??
        undefined;
      if (!bff) return null;
    }
    return {
      id: bff.id,
      bff,
      session: { user: bffSessionToAuthUser(bff), expiresAt: bff.expires_at },
    };
  }

  // Preview sessions use the same shared store in a separate preview schema.
  const row = (await authDatabase()
    .prepare(
      `SELECT a.*, s.expires_at FROM auth_sessions s JOIN accounts a ON a.id=s.user_id
       WHERE s.id=? AND s.user_id=? AND s.expires_at>?`,
    )
    .get(payload.jti, payload.sub, Date.now())) as
    | (AccountRow & { expires_at: number })
    | undefined;
  if (!row || row.expires_at !== payload.exp * 1000) return null;
  return {
    id: payload.jti,
    session: { user: publicUser(row), expiresAt: row.expires_at },
  };
}

async function signSessionCookieJwt(
  userId: string,
  sessionId: string,
  ttlSeconds: number,
) {
  const now = Math.floor(Date.now() / 1000);
  const expires = now + ttlSeconds;
  const jwt = await new SignJWT({})
    .setProtectedHeader({ alg: "HS256", typ: "JWT" })
    .setIssuer(ISSUER)
    .setAudience(AUDIENCE)
    .setSubject(userId)
    .setJti(sessionId)
    .setIssuedAt(now)
    .setExpirationTime(expires)
    .sign(signingKey());
  return { jwt, expiresMs: expires * 1000 };
}

export async function createUserBffSessionResponse(
  tokens: BackendTokenPairResponse,
  account: BackendPrivateAccountResponse,
  request: NextRequest,
  options: { status?: number; displayName?: string | null } = {},
): Promise<NextResponse<AuthSession>> {
  const old = await authenticatedSession(request);
  if (old?.bff) {
    await deleteBffSession(old.bff.id);
  }
  const sessionId = randomUUID();
  const { jwt, expiresMs } = await signSessionCookieJwt(
    tokens.user_id,
    sessionId,
    USER_SESSION_SECONDS,
  );
  const row: BffSessionRow = {
    id: sessionId,
    subject_type: "user",
    user_id: tokens.user_id,
    public_profile_id: tokens.public_profile_id,
    pseudonym_handle: tokens.pseudonym_handle,
    display_name: options.displayName || tokens.pseudonym_handle,
    email: account.email,
    phone_number: account.phone,
    roles_json: JSON.stringify(account.roles),
    is_fayda_verified: account.is_fayda_verified_dummy ? 1 : 0,
    safety_pledge_accepted_at: account.safety_pledge_accepted_at,
    preferred_lang: resolveRequestLang(request, account.preferred_lang),
    camouflage_enabled: account.camouflage_enabled ? 1 : 0,
    access_token_enc: encryptSecret(tokens.access_token),
    refresh_token_enc: encryptSecret(tokens.refresh_token),
    access_expires_at: Date.now() + tokens.expires_in * 1000,
    expires_at: expiresMs,
  };
  await saveBffSession(row);
  const response = privateResponse<AuthSession>(
    { user: bffSessionToAuthUser(row), expiresAt: expiresMs },
    options.status ?? 200,
  );
  response.cookies.set(sessionCookieName(), jwt, {
    ...cookieOptions(),
    maxAge: USER_SESSION_SECONDS,
    expires: new Date(expiresMs),
  });
  response.cookies.set("adey_language", row.preferred_lang, {
    path: "/",
    sameSite: "lax",
    secure: process.env.NODE_ENV === "production",
    maxAge: 31_536_000,
  });
  return response;
}

export async function createGuestBffSessionResponse(
  guest: BackendGuestResponse,
  request: NextRequest,
  status = 201,
): Promise<NextResponse<AuthSession>> {
  const old = await authenticatedSession(request);
  if (old?.bff) {
    await deleteBffSession(old.bff.id);
  }
  const sessionId = randomUUID();
  const ttl = Math.min(GUEST_SESSION_SECONDS, Math.max(60, guest.expires_in));
  const { jwt, expiresMs } = await signSessionCookieJwt(
    guest.guest_id,
    sessionId,
    ttl,
  );
  const row: BffSessionRow = {
    id: sessionId,
    subject_type: "guest",
    user_id: guest.guest_id,
    public_profile_id: null,
    pseudonym_handle: null,
    display_name: "Guest",
    email: null,
    phone_number: null,
    roles_json: JSON.stringify(["guest"]),
    is_fayda_verified: 0,
    safety_pledge_accepted_at: null,
    preferred_lang: guest.preferred_lang || "en",
    camouflage_enabled: 0,
    access_token_enc: encryptSecret(guest.guest_token),
    refresh_token_enc: null,
    access_expires_at: expiresMs,
    expires_at: expiresMs,
  };
  await saveBffSession(row);
  const response = privateResponse<AuthSession>(
    { user: bffSessionToAuthUser(row), expiresAt: expiresMs },
    status,
  );
  response.cookies.set(sessionCookieName(), jwt, {
    ...cookieOptions(),
    maxAge: ttl,
    expires: new Date(expiresMs),
  });
  response.cookies.set("adey_language", row.preferred_lang, {
    path: "/",
    sameSite: "lax",
    secure: process.env.NODE_ENV === "production",
    maxAge: 31_536_000,
  });
  return response;
}

/** Legacy helper retained for preview/test fallback only. */
export async function sessionResponse(
  account: AccountRow,
  request: NextRequest,
  status = 200,
): Promise<NextResponse> {
  const now = Math.floor(Date.now() / 1000),
    expires = now + 3600,
    id = randomUUID();
  const token = await new SignJWT({})
    .setProtectedHeader({ alg: "HS256", typ: "JWT" })
    .setIssuer(ISSUER)
    .setAudience(AUDIENCE)
    .setSubject(account.id)
    .setJti(id)
    .setIssuedAt(now)
    .setExpirationTime(expires)
    .sign(signingKey());
  const old = await authenticatedSession(request);
  const db = authDatabase();
  await db.transaction(async () => {
    if (old)
      await db.prepare("DELETE FROM auth_sessions WHERE id=?").run(old.id);
    await db
      .prepare("INSERT INTO auth_sessions(id,user_id,expires_at) VALUES(?,?,?)")
      .run(id, account.id, expires * 1000);
  });
  const response = privateResponse<AuthSession>(
    { user: publicUser(account), expiresAt: expires * 1000 },
    status,
  );
  response.cookies.set(sessionCookieName(), token, {
    ...cookieOptions(),
    maxAge: 3600,
    expires: new Date(expires * 1000),
  });
  return response;
}

export async function backendSessionFetch<T>(
  request: NextRequest,
  path: string,
  init: {
    method?: "GET" | "POST" | "PATCH" | "PUT" | "DELETE";
    body?: unknown;
    headers?: Record<string, string>;
    timeoutMs?: number;
  } = {},
): Promise<{ data: T; bff: BffSessionRow }> {
  const current = await authenticatedSession(request);
  if (!current?.bff) {
    throw new AuthError("sign_in_required", 401);
  }
  let bff = current.bff;
  const ipHeaders = forwardIpHeaders(request);
  const langHeader = {
    "Accept-Language": resolveRequestLang(request, bff.preferred_lang),
  };
  try {
    const data = await backendFetch<T>(path, {
      ...init,
      token: decryptSecret(bff.access_token_enc),
      headers: { ...ipHeaders, ...langHeader, ...init.headers },
    });
    return { data, bff };
  } catch (error) {
    if (
      error instanceof BackendError &&
      error.status === 401 &&
      bff.subject_type === "user" &&
      bff.refresh_token_enc
    ) {
      const refreshed = await refreshBffSessionRow(bff, ipHeaders);
      if (!refreshed) throw new AuthError("sign_in_required", 401);
      bff = refreshed;
      const data = await backendFetch<T>(path, {
        ...init,
        token: decryptSecret(bff.access_token_enc),
        headers: { ...ipHeaders, ...langHeader, ...init.headers },
      });
      return { data, bff };
    }
    throw error;
  }
}

export async function backendSessionRawFetch(
  request: NextRequest,
  path: string,
  init: {
    method?: "GET" | "POST" | "DELETE";
    body?: FormData;
    headers?: Record<string, string>;
    timeoutMs?: number;
  } = {},
) {
  const current = await authenticatedSession(request);
  if (!current?.bff) {
    throw new AuthError("sign_in_required", 401);
  }
  let bff = current.bff;
  const ipHeaders = forwardIpHeaders(request);
  try {
    return await backendRawFetch(path, {
      ...init,
      token: decryptSecret(bff.access_token_enc),
      headers: { ...ipHeaders, ...init.headers },
    });
  } catch (error) {
    if (
      error instanceof BackendError &&
      error.status === 401 &&
      bff.subject_type === "user" &&
      bff.refresh_token_enc
    ) {
      const refreshed = await refreshBffSessionRow(bff, ipHeaders);
      if (!refreshed) throw new AuthError("sign_in_required", 401);
      bff = refreshed;
      return await backendRawFetch(path, {
        ...init,
        token: decryptSecret(bff.access_token_enc),
        headers: { ...ipHeaders, ...init.headers },
      });
    }
    throw error;
  }
}

export async function optionalBackendSessionFetch<T>(
  request: NextRequest,
  path: string,
  init: {
    method?: "GET" | "POST" | "PATCH" | "PUT" | "DELETE";
    body?: unknown;
    headers?: Record<string, string>;
    timeoutMs?: number;
  } = {},
): Promise<{ data: T; bff: BffSessionRow | null }> {
  const current = await authenticatedSession(request);
  if (current?.bff) {
    try {
      return await backendSessionFetch<T>(request, path, init);
    } catch (error) {
      if (error instanceof AuthError && error.code === "sign_in_required") {
        // Fall through to public unauthenticated fetch when BFF session has expired
      } else {
        throw error;
      }
    }
  }
  const ipHeaders = forwardIpHeaders(request);
  const langHeader = { "Accept-Language": resolveRequestLang(request) };
  const data = await backendFetch<T>(path, {
    ...init,
    headers: { ...ipHeaders, ...langHeader, ...init.headers },
  });
  return { data, bff: null };
}

export function resolveRequestLang(
  request: NextRequest,
  fallbackLang?: string | null,
): "en" | "am" | "om" | "ti" | "so" {
  const supported = ["en", "am", "om", "ti", "so"] as const;
  const candidates = [
    request.nextUrl.searchParams.get("lang"),
    request.cookies.get("adey_language")?.value,
    fallbackLang,
  ];
  for (const raw of candidates) {
    const clean = raw?.trim().toLowerCase();
    if (clean && (supported as readonly string[]).includes(clean)) {
      return clean as (typeof supported)[number];
    }
  }
  return "en";
}

export async function readJsonBody(
  request: NextRequest,
  maxBytes = 16_384,
): Promise<unknown> {
  if (
    request.headers.get("content-type")?.split(";")[0].trim() !==
    "application/json"
  ) {
    throw new AuthError("json_required", 415);
  }
  try {
    return JSON.parse(
      new TextDecoder().decode(await readBoundedBody(request, maxBytes)),
    );
  } catch {
    throw new AuthError("invalid_request", 400);
  }
}

export function authFailure(error: unknown): NextResponse {
  if (!(error instanceof AuthError) && !(error instanceof BackendError)) {
    logServerFailure("storage_or_auth", error);
  }
  if (error instanceof BackendError) {
    const code = error.status === 429 ? "try_later" : error.code;
    const response = privateResponse(
      {
        error: code,
        ...(error.backendMessage ? { message: error.backendMessage } : {}),
      },
      error.status,
    );
    if (error.status === 429) {
      response.headers.set("Retry-After", error.retryAfter ?? "60");
    }
    return response;
  }
  const response = privateResponse(
    { error: error instanceof AuthError ? error.code : "unavailable" },
    error instanceof AuthError ? error.status : 503,
  );
  if (error instanceof AuthError && error.status === 429) {
    response.headers.set("Retry-After", error.retryAfter ?? "900");
  }
  return response;
}
