import "server-only";
import { logServerFailure } from "./server-diagnostics";

export class BackendError extends Error {
  constructor(
    public readonly code: string,
    public readonly status: number,
    public readonly retryAfter?: string,
    public readonly details?: unknown,
    public readonly backendMessage?: string,
  ) {
    super(`Backend request failed (${status}: ${code})`);
    this.name = "BackendError";
  }
}

export function getBackendApiUrl(): string {
  const raw = (process.env.BACKEND_API_URL ?? "http://127.0.0.1:8000/api/v1").trim();
  const url = new URL(raw);
  if (url.username || url.password) {
    throw new Error("BACKEND_API_URL must not embed credentials.");
  }
  const loopback = ["localhost", "127.0.0.1", "[::1]"].includes(url.hostname);
  if (url.protocol !== "https:" && !(url.protocol === "http:" && loopback)) {
    throw new Error("BACKEND_API_URL must use HTTPS unless targeting localhost.");
  }
  return url.href.replace(/\/+$/u, "");
}

export interface BackendTokenPairResponse {
  access_token: string;
  refresh_token: string;
  token_type: "bearer";
  expires_in: number;
  user_id: string;
  public_profile_id: string;
  pseudonym_handle: string;
  roles: string[];
}

export interface BackendGuestResponse {
  guest_id: string;
  guest_token: string;
  token_type: "bearer";
  expires_in: number;
  preferred_lang: string;
}

export interface BackendPrivateAccountResponse {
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
}

export interface BackendSafetyPledgeResponse {
  accepted_at: string;
  notice: string;
}

function extractBackendError(
  status: number,
  payload: unknown,
): { code: string; details?: unknown; message?: string } {
  if (payload && typeof payload === "object" && !Array.isArray(payload)) {
    const rec = payload as Record<string, unknown>;
    if (rec.error && typeof rec.error === "object" && !Array.isArray(rec.error)) {
      const err = rec.error as Record<string, unknown>;
      if (typeof err.code === "string" && err.code) {
        return {
          code: err.code,
          details: err.details,
          message: typeof err.message === "string" && err.message ? err.message : undefined,
        };
      }
    }
    if (typeof rec.error === "string" && rec.error) {
      return {
        code: rec.error,
        message: typeof rec.message === "string" && rec.message ? rec.message : undefined,
      };
    }
    if (status === 422) {
      return { code: "invalid_request", details: rec.detail };
    }
  }
  return { code: `http_${status}` };
}

export async function backendFetch<T>(
  path: string,
  init: {
    method?: "GET" | "POST" | "PATCH" | "PUT" | "DELETE";
    body?: unknown;
    token?: string;
    headers?: Record<string, string>;
    timeoutMs?: number;
  } = {},
): Promise<T> {
  const base = getBackendApiUrl();
  const cleanPath = path.replace(/^\/+/u, "");
  const target = `${base}/${cleanPath}`;
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), init.timeoutMs ?? 15_000);
  try {
    const headers: Record<string, string> = {
      Accept: "application/json",
      ...(init.body === undefined ? {} : { "Content-Type": "application/json" }),
      ...(init.token ? { Authorization: `Bearer ${init.token}` } : {}),
      ...init.headers,
    };
    const response = await fetch(target, {
      method: init.method ?? "GET",
      headers,
      body: init.body === undefined ? undefined : JSON.stringify(init.body),
      cache: "no-store",
      redirect: "error",
      signal: controller.signal,
    });
    const raw = response.status === 204 ? "" : await response.text();
    let data: unknown = undefined;
    if (raw) {
      try {
        data = JSON.parse(raw);
      } catch {
        if (response.ok) {
          throw new BackendError("invalid_response", 502);
        }
      }
    }
    if (!response.ok) {
      const extracted = extractBackendError(response.status, data);
      const retryAfter = response.headers.get("retry-after") ?? undefined;
      throw new BackendError(
        extracted.code,
        response.status,
        retryAfter,
        extracted.details,
        extracted.message,
      );
    }
    return data as T;
  } catch (error) {
    if (error instanceof BackendError) throw error;
    logServerFailure("backend_fetch", error);
    throw new BackendError("unavailable", 503);
  } finally {
    clearTimeout(timer);
  }
}

export async function backendRawFetch(
  path: string,
  init: {
    method?: "GET" | "POST" | "DELETE";
    body?: FormData;
    token: string;
    headers?: Record<string, string>;
    timeoutMs?: number;
  },
): Promise<{ status: number; bytes: Uint8Array; contentType: string; json?: unknown }> {
  const base = getBackendApiUrl();
  const cleanPath = path.replace(/^\/+/u, "");
  const target = `${base}/${cleanPath}`;
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), init.timeoutMs ?? 20_000);
  try {
    const response = await fetch(target, {
      method: init.method ?? "GET",
      headers: {
        Authorization: `Bearer ${init.token}`,
        ...init.headers,
      },
      body: init.body,
      cache: "no-store",
      redirect: "error",
      signal: controller.signal,
    });
    const buf = new Uint8Array(await response.arrayBuffer());
    const contentType = response.headers.get("content-type") || "application/octet-stream";
    if (!response.ok) {
      let data: unknown;
      try {
        data = JSON.parse(new TextDecoder().decode(buf));
      } catch {
        data = undefined;
      }
      const extracted = extractBackendError(response.status, data);
      throw new BackendError(
        extracted.code,
        response.status,
        response.headers.get("retry-after") ?? undefined,
        extracted.details,
      );
    }
    let json: unknown;
    if (contentType.includes("application/json") && buf.length > 0) {
      json = JSON.parse(new TextDecoder().decode(buf));
    }
    return { status: response.status, bytes: buf, contentType, json };
  } catch (error) {
    if (error instanceof BackendError) throw error;
    logServerFailure("backend_fetch", error);
    throw new BackendError("unavailable", 503);
  } finally {
    clearTimeout(timer);
  }
}
