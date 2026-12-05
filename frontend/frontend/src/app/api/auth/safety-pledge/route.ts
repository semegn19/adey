import { NextRequest } from "next/server";
import {
  assertSameOrigin,
  AuthError,
  authFailure,
  backendSessionFetch,
  privateResponse,
} from "../../../../lib/auth-server";
import { updateBffSessionMeta } from "../../../../lib/auth-store";
import type { BackendSafetyPledgeResponse } from "../../../../lib/backend-client";

export async function POST(request: NextRequest) {
  try {
    assertSameOrigin(request);
    const { data, bff } = await backendSessionFetch<BackendSafetyPledgeResponse>(
      request,
      "auth/safety-pledge",
      { method: "POST" },
    );
    if (bff.subject_type !== "user") {
      throw new AuthError("registered_account_required", 403);
    }
    (await updateBffSessionMeta(bff.id, { safetyPledgeAcceptedAt: data.accepted_at }));
    return privateResponse(data, 200);
  } catch (error) {
    return authFailure(error);
  }
}
