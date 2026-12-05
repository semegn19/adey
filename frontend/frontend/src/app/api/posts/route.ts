import { NextRequest } from "next/server";
import {
  authenticatedSession,
  AuthError,
  authFailure,
  optionalBackendSessionFetch,
  privateResponse,
  resolveRequestLang,
} from "@/lib/auth-server";
import type { CircleItem, ForumPostItem } from "@/types/phase3";

export async function GET(request: NextRequest) {
  try {
    const rawLimit = Number(request.nextUrl.searchParams.get("limit") ?? "25");
    const rawOffset = Number(request.nextUrl.searchParams.get("offset") ?? "0");
    const limit = Number.isFinite(rawLimit)
      ? Math.min(100, Math.max(1, Math.trunc(rawLimit)))
      : 25;
    const offset = Number.isFinite(rawOffset) ? Math.max(0, Math.trunc(rawOffset)) : 0;
    const circleId = request.nextUrl.searchParams.get("circleId")?.trim() || null;
    if (circleId && !/^[a-f0-9-]{36}$/iu.test(circleId)) {
      throw new AuthError("invalid_request", 400);
    }
    const savedOnly = request.nextUrl.searchParams.get("saved") === "true";

    const current = await authenticatedSession(request);
    const language = resolveRequestLang(request, current?.bff?.preferred_lang);
    const params = new URLSearchParams({
      limit: String(limit),
      offset: String(offset),
    });
    if (circleId) params.set("circle_id", circleId);
    if (savedOnly) params.set("saved_only", "true");

    const [{ data: posts }, { data: circles }] = await Promise.all([
      optionalBackendSessionFetch<ForumPostItem[]>(request, `posts?${params.toString()}`),
      optionalBackendSessionFetch<CircleItem[]>(request, `circles?lang=${language}`),
    ]);

    return privateResponse({ posts, circles });
  } catch (error) {
    return authFailure(error);
  }
}
