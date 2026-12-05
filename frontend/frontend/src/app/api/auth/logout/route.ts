import { NextRequest, NextResponse } from "next/server";
import {
  assertSameOrigin,
  authenticatedSession,
  authFailure,
  clearSessionCookie,
  forwardIpHeaders,
  noStore,
} from "../../../../lib/auth-server";
import { authDatabase, decryptSecret, deleteBffSession } from "../../../../lib/auth-store";
import { backendFetch } from "../../../../lib/backend-client";
import { communityMutate } from "@/lib/community-store";
import { previewEnabled } from "@/lib/preview";
import { randomUUID } from "node:crypto";

export async function POST(request: NextRequest) {
  try {
    assertSameOrigin(request);
    const current = await authenticatedSession(request);
    if (current) {
      if (!current.session.user.email?.endsWith("@preview.invalid") || previewEnabled()) {
        try {
          (await communityMutate(current.session.user.id, { type: "stopSharing" }, randomUUID()));
        } catch {
          // Best-effort transitional cleanup
        }
      }
      if (current.bff) {
        if (current.bff.subject_type === "user" && current.bff.refresh_token_enc) {
          try {
            const refreshToken = decryptSecret(current.bff.refresh_token_enc);
            await backendFetch("auth/logout", {
              method: "POST",
              body: { refresh_token: refreshToken },
              headers: forwardIpHeaders(request),
            });
          } catch {
            // Always clear local BFF session even if backend token was already revoked
          }
        }
        (await deleteBffSession(current.bff.id));
      } else {
        (await authDatabase().prepare("DELETE FROM auth_sessions WHERE id=?").run(current.id));
      }
    }
    return clearSessionCookie(noStore(new NextResponse(null, { status: 204 })));
  } catch (error) {
    return authFailure(error);
  }
}
