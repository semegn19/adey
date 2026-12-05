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

const resetRequestSchema = z.union([
  z.object({ identifier: z.string().trim().min(3).max(255) }).strict(),
  z
    .object({
      method: z.literal("email"),
      email: z.string().trim().toLowerCase().min(3).max(254),
    })
    .strict(),
  z
    .object({
      method: z.literal("phone"),
      phoneNumber: z.string().trim().min(3).max(32),
    })
    .strict(),
]);

export async function POST(request: NextRequest) {
  try {
    assertSameOrigin(request);
    const clientIp = clientRateLimitIp(request);
    if (!(await consumeAuthLimit(`bff:pwdreset-req:ip:${clientIp}`, 10, 60_000))) {
      throw new AuthError("try_later", 429);
    }

    const parsed = resetRequestSchema.safeParse(await readJsonBody(request, 2048));
    if (!parsed.success) throw new AuthError("invalid_request", 400);

    const identifier =
      "identifier" in parsed.data
        ? parsed.data.identifier
        : parsed.data.method === "email"
          ? parsed.data.email
          : parsed.data.phoneNumber;

    const ipHeaders = forwardIpHeaders(request);
    const result = await backendFetch<{ status: "accepted"; message: string }>(
      "auth/password-reset/request",
      {
        method: "POST",
        body: { identifier },
        headers: ipHeaders,
      },
    );
    return privateResponse(result, 202);
  } catch (error) {
    return authFailure(error);
  }
}
