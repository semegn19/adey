import { NextRequest } from "next/server";
import { z } from "zod";
import {
  assertSameOrigin,
  authenticatedSession,
  AuthError,
  authFailure,
  backendSessionFetch,
  privateResponse,
  readJsonBody,
} from "@/lib/auth-server";
import { consumeAuthLimit } from "@/lib/auth-store";

const stepUpSchema = z
  .object({
    currentPassword: z.string().min(1).max(128),
  })
  .strict();

export async function POST(request: NextRequest) {
  try {
    assertSameOrigin(request);
    const current = await authenticatedSession(request);
    if (!current || current.session.user.isGuest) {
      throw new AuthError("sign_in_required", 401);
    }
    if (!(await consumeAuthLimit(`bff:stepup:${current.session.user.id}`, 10, 60_000))) {
      throw new AuthError("try_later", 429);
    }

    const parsed = stepUpSchema.safeParse(await readJsonBody(request, 2048));
    if (!parsed.success) throw new AuthError("invalid_request", 400);

    const { data } = await backendSessionFetch<{
      step_up_token: string;
      expires_in: number;
    }>(request, "auth/step-up", {
      method: "POST",
      body: { current_password: parsed.data.currentPassword },
    });

    return privateResponse({
      stepUpToken: data.step_up_token,
      expiresIn: data.expires_in,
    });
  } catch (error) {
    return authFailure(error);
  }
}
