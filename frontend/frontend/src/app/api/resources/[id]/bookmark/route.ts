import { NextRequest } from "next/server";
import {
  assertSameOrigin,
  AuthError,
  authFailure,
  backendSessionFetch,
  privateResponse,
} from "@/lib/auth-server";
import type { ResourceBookmarkResponse } from "@/types/phase2";

type Context = { params: Promise<{ id: string }> };

export async function POST(request: NextRequest, context: Context) {
  try {
    assertSameOrigin(request);
    const { id } = await context.params;
    if (!/^[a-f0-9-]{36}$/iu.test(id)) {
      throw new AuthError("invalid_request", 400);
    }
    const { data } = await backendSessionFetch<ResourceBookmarkResponse>(
      request,
      `resources/${id}/bookmark`,
      { method: "POST" },
    );
    return privateResponse(data);
  } catch (error) {
    return authFailure(error);
  }
}
