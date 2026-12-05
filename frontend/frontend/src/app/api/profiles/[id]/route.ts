import { NextRequest } from "next/server";
import { z } from "zod";
import {
  assertSameOrigin,
  AuthError,
  authFailure,
  backendSessionFetch,
  optionalBackendSessionFetch,
  privateResponse,
  readJsonBody,
} from "@/lib/auth-server";
import type { PublicProfileView } from "@/types/phase3";

type Context = { params: Promise<{ id: string }> };

const actionSchema = z
  .object({
    action: z.enum(["block", "unblock"]),
  })
  .strict();

export async function GET(request: NextRequest, context: Context) {
  try {
    const { id } = await context.params;
    if (!/^[a-f0-9-]{36}$/iu.test(id)) throw new AuthError("invalid_request", 400);
    const { data } = await optionalBackendSessionFetch<PublicProfileView>(
      request,
      `profiles/${id}`,
    );
    return privateResponse({ profile: data });
  } catch (error) {
    return authFailure(error);
  }
}

export async function POST(request: NextRequest, context: Context) {
  try {
    assertSameOrigin(request);
    const { id } = await context.params;
    if (!/^[a-f0-9-]{36}$/iu.test(id)) throw new AuthError("invalid_request", 400);
    const parsed = actionSchema.safeParse(await readJsonBody(request, 1024));
    if (!parsed.success) throw new AuthError("invalid_request", 400);

    await backendSessionFetch<void>(request, `users/${id}/block`, {
      method: parsed.data.action === "block" ? "POST" : "DELETE",
    });
    return privateResponse({ blocked: parsed.data.action === "block" });
  } catch (error) {
    return authFailure(error);
  }
}
