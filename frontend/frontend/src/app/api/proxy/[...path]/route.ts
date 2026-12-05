import { NextRequest, NextResponse } from "next/server";
import { assertSameOrigin, authenticatedSession, AuthError, authFailure, clearSessionCookie, noStore, readBoundedBody } from "../../../../lib/auth-server";

type Context = { params: Promise<{ path: string[] }> };
/** Only the implemented support API is exposed, never arbitrary URLs or auth routes. */
function allowed(path: string, method: string): boolean {
  if (path === "support/config") return method === "GET";
  if (path === "support/requests") return method === "POST";
  if (path === "support/request") return ["GET", "PATCH", "DELETE"].includes(method);
  if (path === "support/partner") return method === "GET";
  return /^support\/partner\/[a-f0-9-]{36}$/u.test(path) && method === "PATCH";
}

async function proxy(request: NextRequest, context: Context) {
  try {
    if (!["GET", "HEAD"].includes(request.method)) assertSameOrigin(request);
    if (!await authenticatedSession(request)) return clearSessionCookie(authFailure(new AuthError("sign_in_required", 401)));
    const { path: segments } = await context.params;
    if (!segments.every(segment => /^[a-z0-9-]+$/u.test(segment)) || request.nextUrl.search) throw new AuthError("invalid_request", 400);
    const path = segments.join("/");
    if (!allowed(path, request.method)) throw new AuthError("not_found", 404);
    const upstream = new URL(process.env.ADEY_UPSTREAM_API_URL || "http://127.0.0.1:4187/api/");
    if (upstream.username || upstream.password || upstream.search || upstream.hash
      || !["http:", "https:"].includes(upstream.protocol)
      || upstream.protocol === "http:" && !["127.0.0.1", "localhost", "[::1]"].includes(upstream.hostname)) throw new AuthError("unavailable", 503);
    upstream.pathname = `${upstream.pathname.replace(/\/$/u, "")}/${path}`;
    if (upstream.origin === request.nextUrl.origin) throw new AuthError("unavailable", 503);
    const headers = new Headers({ Accept: "application/json" });
    // Account JWTs never leave this server. The existing API uses a different
    // bearer recovery/reviewer code; never elevate a signed-in user to reviewer.
    const authorization = request.headers.get("authorization");
    if (authorization) {
      if (!/^Bearer [a-f0-9]{64}$/u.test(authorization)) throw new AuthError("code_required", 401);
      headers.set("Authorization", authorization);
    }
    let body: Uint8Array | undefined;
    if (["POST", "PATCH"].includes(request.method)) {
      if (request.headers.get("content-type")?.split(";")[0].trim() !== "application/json") throw new AuthError("json_required", 415);
      body = await readBoundedBody(request, 4096); headers.set("Content-Type", "application/json");
    }
    const controller = new AbortController();
    const abort = () => controller.abort();
    request.signal.addEventListener("abort", abort, { once: true });
    if (request.signal.aborted) controller.abort();
    const timer = setTimeout(abort, 15000);
    try {
      const response = await fetch(upstream, { method: request.method, headers,
        body: body ? Buffer.from(body) : undefined, cache: "no-store", redirect: "error", signal: controller.signal });
      if (!response.headers.get("content-type")?.includes("application/json")) throw new AuthError("upstream_invalid_response", 502);
      const bytes = await readBoundedBody(response, 1_000_000);
      let data: unknown;
      try { data = JSON.parse(new TextDecoder().decode(bytes)); } catch { throw new AuthError("upstream_invalid_response", 502); }
      // Do not forward upstream cookies, redirects, identity or CORS headers.
      return noStore(NextResponse.json(data, { status: response.status }));
    } catch (error) {
      if (error instanceof AuthError) throw error;
      throw new AuthError(controller.signal.aborted ? "upstream_timeout" : "upstream_unavailable", 502);
    } finally { clearTimeout(timer); request.signal.removeEventListener("abort", abort); }
  } catch (error) { return authFailure(error); }
}

export const GET = proxy;
export const POST = proxy;
export const PATCH = proxy;
export const DELETE = proxy;
export function OPTIONS() { return authFailure(new AuthError("cross_origin_not_allowed", 403)); }
