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

const MAX_AUDIO_BYTES = 5 * 1024 * 1024;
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

    const rawPhrase = String(incoming.get("phrase") ?? "Adey").trim().slice(0, 60);
    const rawLang = incoming.get("language");
    const requestedLang =
      typeof rawLang === "string" && SUPPORTED_LANGS.has(rawLang.trim().toLowerCase())
        ? rawLang.trim().toLowerCase()
        : resolveRequestLang(request, current?.bff?.preferred_lang);

    const outgoing = new FormData();
    outgoing.append("audio", audio, audio.name || "wake-clip.webm");
    outgoing.append("phrase", rawPhrase || "Adey");
    outgoing.append("language", requestedLang);
    outgoing.append("mic_permission_confirmed", "true");

    const res = await backendSessionRawFetch(request, "voice/wake-check", {
      method: "POST",
      body: outgoing,
      timeoutMs: 15_000,
    });
    return privateResponse(res.json);
  } catch (error) {
    return authFailure(error);
  }
}
