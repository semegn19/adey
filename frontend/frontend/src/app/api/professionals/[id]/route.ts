import { NextRequest } from "next/server";
import {
  authenticatedSession,
  AuthError,
  authFailure,
  optionalBackendSessionFetch,
  privateResponse,
  resolveRequestLang,
} from "@/lib/auth-server";
import type { PublicProfessionalItem } from "@/types/phase2";

type Context = { params: Promise<{ id: string }> };

export async function GET(request: NextRequest, context: Context) {
  try {
    const { id } = await context.params;
    if (!/^[a-f0-9-]{36}$/iu.test(id)) throw new AuthError("invalid_request", 400);
    const current = await authenticatedSession(request);
    const language = resolveRequestLang(request, current?.bff?.preferred_lang);
    const { data } = await optionalBackendSessionFetch<PublicProfessionalItem>(
      request,
      `directory/professionals/${id}?lang=${encodeURIComponent(language)}`,
    );
    return privateResponse({ professional: data });
  } catch (error) {
    return authFailure(error);
  }
}
