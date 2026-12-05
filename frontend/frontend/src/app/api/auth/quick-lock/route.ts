import { NextRequest, NextResponse } from "next/server";
import {
  assertSameOrigin,
  authenticatedSession,
  authFailure,
  backendSessionFetch,
  clearSessionCookie,
  noStore,
} from "../../../../lib/auth-server";
import { deleteBffSession } from "../../../../lib/auth-store";

export async function POST(request: NextRequest) {
  try {
    assertSameOrigin(request);
    const current = await authenticatedSession(request);
    if (current?.bff) {
      if (current.bff.subject_type === "user") {
        await Promise.allSettled([
          backendSessionFetch(request, "location-shares/stop-all", { method: "POST" }),
          backendSessionFetch(request, "me/account", {
            method: "PATCH",
            body: { camouflage_enabled: true },
          }),
          backendSessionFetch(request, "auth/quick-lock", { method: "POST" }),
        ]);
      }
      (await deleteBffSession(current.bff.id));
    }
    return clearSessionCookie(noStore(new NextResponse(null, { status: 204 })));
  } catch (error) {
    return authFailure(error);
  }
}
