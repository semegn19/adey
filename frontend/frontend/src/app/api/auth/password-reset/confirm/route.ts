import { NextRequest } from "next/server";
import { z } from "zod";
import {
  assertSameOrigin,
  AuthError,
  authFailure,
  clientRateLimitIp,
  forwardIpHeaders,
  privateResponse,
  readJsonBody,
} from "@/lib/auth-server";
import { consumeAuthLimit } from "@/lib/auth-store";
import { backendFetch } from "@/lib/backend-client";

const resetConfirmSchema = z
  .object({
    token: z.string().trim().min(16).max(512),
    newPassword: z.string().min(8).max(128),
  })
  .strict();

export async function POST(request: NextRequest) {
  try {
    assertSameOrigin(request);
    const clientIp = clientRateLimitIp(request);
    if (!(await consumeAuthLimit(`bff:pwdreset-confirm:ip:${clientIp}`, 10, 60_000))) {
      throw new AuthError("try_later", 429);
    }

    const parsed = resetConfirmSchema.safeParse(await readJsonBody(request, 2048));
    if (!parsed.success) throw new AuthError("invalid_request", 400);

    const result = await backendFetch<{ status: "password_updated" }>(
      "auth/password-reset/confirm",
      {
        method: "POST",
        body: {
          token: parsed.data.token,
          new_password: parsed.data.newPassword,
        },
        headers: forwardIpHeaders(request),
      },
    );
    return privateResponse(result);
  } catch (error) {
    return authFailure(error);
  }
}
