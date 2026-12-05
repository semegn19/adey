import { NextRequest } from "next/server";
import {
  authenticatedSession,
  authFailure,
  optionalBackendSessionFetch,
  privateResponse,
  resolveRequestLang,
} from "@/lib/auth-server";
import type { PublicProfessionalItem } from "@/types/phase2";

export async function GET(request: NextRequest) {
  try {
    const current = await authenticatedSession(request);
    const language = resolveRequestLang(request, current?.bff?.preferred_lang);
    const params = new URLSearchParams({ lang: language });
    const specialty = request.nextUrl.searchParams.get("specialty")?.trim();
    const q = request.nextUrl.searchParams.get("q")?.trim();
    if (specialty) params.set("specialty", specialty);
    if (q) params.set("q", q);
    const qs = params.toString();
    const { data } = await optionalBackendSessionFetch<PublicProfessionalItem[]>(
      request,
      `directory/professionals?${qs}`,
    );
    return privateResponse({ professionals: data });
  } catch (error) {
    return authFailure(error);
  }
}
