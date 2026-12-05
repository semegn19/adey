import { NextRequest, NextResponse } from "next/server";
import {
  assertSameOrigin,
  AuthError,
  authFailure,
  backendSessionRawFetch,
  noStore,
  privateResponse,
} from "@/lib/auth-server";
import { MAX_AUDIO_UPLOAD_BYTES, validateUploadFile } from "@/lib/upload-validation";
import type { DiaryEntryItem } from "@/types/phase4";

type Context = { params: Promise<{ id: string }> };

export async function GET(request: NextRequest, context: Context) {
  try {
    const { id } = await context.params;
    if (!/^[a-f0-9-]{36}$/iu.test(id)) throw new AuthError("invalid_request", 400);
    const res = await backendSessionRawFetch(request, `diary/entries/${id}/audio`, {
      method: "GET",
    });
    const out = new NextResponse(Buffer.from(res.bytes), {
      status: 200,
      headers: {
        "Content-Type": res.contentType,
        "Content-Disposition": 'attachment; filename="diary-audio.webm"',
      },
    });
    return noStore(out);
  } catch (error) {
    return authFailure(error);
  }
}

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
    outgoing.append("file", file, file.name || "recording.webm");
    const res = await backendSessionRawFetch(request, `diary/entries/${id}/audio`, {
      method: "POST",
      body: outgoing,
      timeoutMs: 30_000,
    });
    return privateResponse({ entry: res.json as DiaryEntryItem });
  } catch (error) {
    return authFailure(error);
  }
}
