import { NextRequest } from "next/server";
import { z } from "zod";
import {
  assertSameOrigin,
  authenticatedSession,
  AuthError,
  authFailure,
  backendSessionFetch,
  privateResponse,
  readJsonBody,
  resolveRequestLang,
} from "@/lib/auth-server";
import { updateBffSessionMeta } from "@/lib/auth-store";
import type { BackendPrivateAccountResponse } from "@/lib/backend-client";
import type { PreferencesResponse, SupportedLanguage } from "@/types/phase2";

const patchSchema = z
  .object({
    language: z.enum(["en", "am", "om", "ti", "so"]).optional(),
    camouflageEnabled: z.boolean().optional(),
  })
  .strict();

function setLanguageCookie(
  response: ReturnType<typeof privateResponse<PreferencesResponse>>,
  language: SupportedLanguage,
) {
  response.cookies.set("adey_language", language, {
    path: "/",
    sameSite: "lax",
    secure: process.env.NODE_ENV === "production",
    maxAge: 31_536_000,
  });
  return response;
}

export async function GET(request: NextRequest) {
  try {
    const current = await authenticatedSession(request);
    const language = resolveRequestLang(request, current?.bff?.preferred_lang);
    const camouflageEnabled = Boolean(current?.bff?.camouflage_enabled);
    return privateResponse<PreferencesResponse>({ language, camouflageEnabled });
  } catch (error) {
    return authFailure(error);
  }
}

export async function PATCH(request: NextRequest) {
  try {
    assertSameOrigin(request);
    const parsed = patchSchema.safeParse(await readJsonBody(request, 2048));
    if (!parsed.success) throw new AuthError("invalid_request", 400);

    const current = await authenticatedSession(request);
    let language = resolveRequestLang(request, current?.bff?.preferred_lang);
    let camouflageEnabled = Boolean(current?.bff?.camouflage_enabled);

    if (current?.bff?.subject_type === "user") {
      const { data, bff } = await backendSessionFetch<BackendPrivateAccountResponse>(
        request,
        "me/account",
        {
          method: "PATCH",
          body: {
            ...(parsed.data.language ? { preferred_lang: parsed.data.language } : {}),
            ...(parsed.data.camouflageEnabled !== undefined
              ? { camouflage_enabled: parsed.data.camouflageEnabled }
              : {}),
          },
        },
      );
      language = parsed.data.language ?? resolveRequestLang(request, data.preferred_lang);
      camouflageEnabled = data.camouflage_enabled;
      (await updateBffSessionMeta(bff.id, {
        preferredLang: language,
        camouflageEnabled,
      }));
    } else if (current?.bff) {
      if (parsed.data.language) language = parsed.data.language;
      if (parsed.data.camouflageEnabled !== undefined) {
        camouflageEnabled = parsed.data.camouflageEnabled;
      }
      (await updateBffSessionMeta(current.bff.id, {
        preferredLang: language,
        camouflageEnabled,
      }));
    } else if (parsed.data.language) {
      language = parsed.data.language;
    }

    const res = privateResponse<PreferencesResponse>({ language, camouflageEnabled });
    return setLanguageCookie(res, language);
  } catch (error) {
    return authFailure(error);
  }
}
