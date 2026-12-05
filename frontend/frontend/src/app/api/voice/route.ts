import { NextRequest } from "next/server";
import { z } from "zod";
import {
  assertSameOrigin,
  AuthError,
  authFailure,
  optionalBackendSessionFetch,
  privateResponse,
  readJsonBody,
} from "@/lib/auth-server";
import type { VoiceInterpretResult } from "@/types/phase5";

const voiceSchema = z
  .object({
    transcript: z.string().trim().min(1).max(500),
    language: z.enum(["en", "am", "om", "ti", "so"]).default("en"),
    micPermissionConfirmed: z.boolean(),
  })
  .strict();

export async function POST(request: NextRequest) {
  try {
    assertSameOrigin(request);
    const parsed = voiceSchema.safeParse(await readJsonBody(request, 4096));
    if (!parsed.success) throw new AuthError("invalid_request", 400);

    const { data } = await optionalBackendSessionFetch<VoiceInterpretResult>(
      request,
      "voice/interpret",
      {
        method: "POST",
        body: {
          transcript: parsed.data.transcript,
          language: parsed.data.language,
          mic_permission_confirmed: parsed.data.micPermissionConfirmed,
        },
      },
    );
    return privateResponse({ result: data });
  } catch (error) {
    return authFailure(error);
  }
}
