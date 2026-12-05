import { NextRequest } from "next/server";
import {
  assertSameOrigin,
  authenticatedSession,
  authFailure,
  createGuestBffSessionResponse,
  forwardIpHeaders,
  privateResponse,
  readBoundedBody,
} from "../../../../lib/auth-server";
import { backendFetch, type BackendGuestResponse } from "../../../../lib/backend-client";

const SUPPORTED_LANGS = new Set(["en", "am", "om", "ti", "so"]);

export async function POST(request: NextRequest) {
  try {
    assertSameOrigin(request);
    const current = await authenticatedSession(request);
    if (current) {
      return privateResponse(current.session, 200);
    }

    let preferredLang = request.cookies.get("adey_language")?.value ?? "en";
    if (request.headers.get("content-type")?.split(";")[0].trim() === "application/json") {
      try {
        const raw = JSON.parse(new TextDecoder().decode(await readBoundedBody(request, 1024)));
        if (
          raw &&
          typeof raw === "object" &&
          typeof (raw as { preferred_lang?: unknown }).preferred_lang === "string"
        ) {
          preferredLang = (raw as { preferred_lang: string }).preferred_lang;
        }
      } catch {
        // Ignore empty/malformed optional body and fall back to cookie/default
      }
    }
    if (!SUPPORTED_LANGS.has(preferredLang)) {
      preferredLang = "en";
    }

    const guest = await backendFetch<BackendGuestResponse>("auth/guest", {
      method: "POST",
      body: { preferred_lang: preferredLang },
      headers: forwardIpHeaders(request),
    });
    return await createGuestBffSessionResponse(guest, request, 201);
  } catch (error) {
    return authFailure(error);
  }
}
