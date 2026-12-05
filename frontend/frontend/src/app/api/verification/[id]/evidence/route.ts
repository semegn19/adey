import { NextRequest, NextResponse } from "next/server";
import {
  assertSameOrigin,
  AuthError,
  authFailure,
  backendSessionRawFetch,
  noStore,
  privateResponse,
} from "@/lib/auth-server";
import { MAX_EVIDENCE_UPLOAD_BYTES, validateUploadFile } from "@/lib/upload-validation";
import type { EvidenceRefItem } from "@/types/phase5";

type Context = { params: Promise<{ id: string }> };

export async function GET(request: NextRequest, context: Context) {
  try {
    const { id } = await context.params;
    const evidenceId = request.nextUrl.searchParams.get("evidenceId")?.trim() || "";
    if (!/^[a-f0-9-]{36}$/iu.test(id) || !/^[a-f0-9-]{36}$/iu.test(evidenceId)) {
      throw new AuthError("invalid_request", 400);
    }
    const res = await backendSessionRawFetch(
      request,
      `verifier/applications/${id}/evidence/${evidenceId}`,
      { method: "GET" },
    );
    const out = new NextResponse(Buffer.from(res.bytes), {
      status: 200,
      headers: {
        "Content-Type": res.contentType,
        "Content-Disposition": 'attachment; filename="verification-evidence"',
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
    const evidenceType = String(incoming.get("evidenceType") || "credential").trim();
    if (
      !(file instanceof File) ||
      evidenceType.length < 2 ||
      evidenceType.length > 64
    ) {
      throw new AuthError("invalid_request", 400);
    }
    await validateUploadFile(file, "evidence", MAX_EVIDENCE_UPLOAD_BYTES);

    const outgoing = new FormData();
    outgoing.append("evidence_type", evidenceType);
    outgoing.append("file", file, file.name || "evidence.pdf");

    const res = await backendSessionRawFetch(
      request,
      `verification/applications/${id}/evidence`,
      {
        method: "POST",
        body: outgoing,
        timeoutMs: 30_000,
      },
    );
    return privateResponse({ evidence: res.json as EvidenceRefItem }, 201);
  } catch (error) {
    return authFailure(error);
  }
}
