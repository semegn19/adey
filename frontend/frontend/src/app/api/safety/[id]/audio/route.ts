import { NextRequest } from "next/server";
import {
  assertSameOrigin,
  AuthError,
  authFailure,
  backendSessionFetch,
  backendSessionRawFetch,
  privateResponse,
} from "@/lib/auth-server";
import { MAX_AUDIO_UPLOAD_BYTES, validateUploadFile } from "@/lib/upload-validation";
import type { SafetyEventItem } from "@/types/phase4";

type Context = { params: Promise<{ id: string }> };

export async function POST(request: NextRequest, context: Context) {
  try {
    assertSameOrigin(request);
    const { id } = await context.params;
    if (!/^[a-f0-9-]{36}$/iu.test(id)) throw new AuthError("invalid_request", 400);
    const incoming = await request.formData();
    const file = incoming.get("file");
    if (!(file instanceof File)) {
      throw new AuthError("invalid_request", 400);
    }
    await validateUploadFile(file, "audio", MAX_AUDIO_UPLOAD_BYTES);
    const outgoing = new FormData();
    outgoing.append("file", file, file.name || "safety.webm");

    const res = await backendSessionRawFetch(request, `safety/events/${id}/audio`, {
      method: "POST",
      body: outgoing,
      timeoutMs: 30_000,
    });
    return privateResponse({ event: res.json as SafetyEventItem });
  } catch (error) {
    return authFailure(error);
  }
}

export async function DELETE(request: NextRequest, context: Context) {
  try {
    assertSameOrigin(request);
    const { id } = await context.params;
    if (!/^[a-f0-9-]{36}$/iu.test(id)) throw new AuthError("invalid_request", 400);
    await backendSessionFetch<void>(request, `safety/events/${id}/audio`, {
      method: "DELETE",
    });
    return privateResponse({ deleted: true });
  } catch (error) {
    return authFailure(error);
  }
}
