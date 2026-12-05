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
import type { RagTtsResponse } from "@/types/phase2";

const ttsSchema = z
  .object({
    text: z.string().trim().min(1).max(4000),
    lang: z.enum(["en", "am", "om", "ti", "so"]).optional(),
  })
  .strict();

export async function POST(request: NextRequest) {
  try {
    assertSameOrigin(request);
    const parsed = ttsSchema.safeParse(await readJsonBody(request, 12288));
    if (!parsed.success) throw new AuthError("invalid_request", 400);

    const current = await authenticatedSession(request);
    const language = parsed.data.lang ?? resolveRequestLang(request, current?.bff?.preferred_lang);
    const { data } = await backendSessionFetch<RagTtsResponse>(request, "rag/tts", {
      method: "POST",
      body: { text: parsed.data.text, lang: language },
      timeoutMs: 25_000,
    });
    return privateResponse(data);
  } catch (error) {
    return authFailure(error);
  }
}
