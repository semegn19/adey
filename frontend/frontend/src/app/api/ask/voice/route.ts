import { NextRequest } from "next/server";
import {
  assertSameOrigin,
  authenticatedSession,
  AuthError,
  authFailure,
  backendSessionRawFetch,
  privateResponse,
  resolveRequestLang,
} from "@/lib/auth-server";
import type { RagVoiceResponse } from "@/types/phase2";

const MAX_AUDIO_BYTES = 10 * 1024 * 1024;
const SUPPORTED_LANGS = new Set(["en", "am", "om", "ti", "so"]);

export async function POST(request: NextRequest) {
  try {
    assertSameOrigin(request);
    const current = await authenticatedSession(request);
    const incoming = await request.formData();

    const audio = incoming.get("audio");
    if (!(audio instanceof File) || audio.size === 0 || audio.size > MAX_AUDIO_BYTES) {
      throw new AuthError("invalid_request", 400);
    }

    const micConfirmed = String(incoming.get("mic_permission_confirmed") ?? "") === "true";
    if (!micConfirmed) {
      throw new AuthError("mic_permission_required", 403);
    }

    const rawConvId = incoming.get("conversation_id");
    const conversationId =
      typeof rawConvId === "string" && rawConvId.trim() ? rawConvId.trim() : null;
    if (conversationId && !/^[a-f0-9-]{36}$/iu.test(conversationId)) {
      throw new AuthError("invalid_request", 400);
    }

    const rawLang = incoming.get("lang");
    const requestedLang =
      typeof rawLang === "string" && SUPPORTED_LANGS.has(rawLang.trim().toLowerCase())
        ? rawLang.trim().toLowerCase()
        : resolveRequestLang(request, current?.bff?.preferred_lang);

    const saveHistory = String(incoming.get("save_history") ?? "true") !== "false";
    const includeAudio = String(incoming.get("include_audio") ?? "true") !== "false";

    const outgoing = new FormData();
    outgoing.append("audio", audio, audio.name || "voice.webm");
    outgoing.append("lang", requestedLang);
    outgoing.append("save_history", String(saveHistory));
    outgoing.append("mic_permission_confirmed", "true");
    outgoing.append("include_audio", String(includeAudio));
    if (conversationId) {
      outgoing.append("conversation_id", conversationId);
    }

    const res = await backendSessionRawFetch(request, "rag/voice", {
      method: "POST",
      body: outgoing,
      timeoutMs: 45_000,
    });
    return privateResponse(res.json as RagVoiceResponse);
  } catch (error) {
    return authFailure(error);
  }
}
