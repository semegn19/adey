import { NextRequest } from "next/server";
import { z } from "zod";
import {
  assertSameOrigin,
  authenticatedSession,
  AuthError,
  authFailure,
  privateResponse,
  readBoundedBody,
} from "@/lib/auth-server";
import { consumeAuthLimit } from "@/lib/auth-store";
import { communityMutate, communitySnapshot } from "@/lib/community-store";
import { communityEnvelopeSchema } from "@/types/community";
import { previewEnabled } from "@/lib/preview";

const querySchema = z
  .object({
    circle: z.coerce.number().int().min(0).max(5).optional(),
    beforePost: z.coerce.number().int().positive().optional(),
    thread: z.string().uuid().optional(),
    beforeMessage: z.coerce.number().int().positive().optional(),
  })
  .strict();
async function handle(request: NextRequest, mutate: boolean) {
  try {
    if (mutate) assertSameOrigin(request);
    const current = await authenticatedSession(request);
    if (!current || (current.session.user.email?.endsWith("@preview.invalid") && !previewEnabled()))
      throw new AuthError("sign_in_required", 401);
    const user = current.session.user.id;
    if (
      !(await consumeAuthLimit(
        `community:${mutate ? "write" : "read"}:${user}`,
        mutate ? 90 : 180,
        60000,
      ))
    )
      throw new AuthError("try_later", 429);
    const query = querySchema.safeParse(
      Object.fromEntries(request.nextUrl.searchParams),
    );
    if (!query.success) throw new AuthError("invalid_request", 400);
    if (mutate) {
      if (
        request.headers.get("content-type")?.split(";")[0] !==
        "application/json"
      )
        throw new AuthError("json_required", 415);
      let raw: unknown;
      try {
        raw = JSON.parse(
          new TextDecoder().decode(await readBoundedBody(request, 20000)),
        );
      } catch {
        throw new AuthError("invalid_request", 400);
      }
      const body = communityEnvelopeSchema.safeParse(raw);
      if (!body.success) throw new AuthError("invalid_request", 400);
      (await communityMutate(user, body.data.command, body.data.requestId));
    }
    return privateResponse((await communitySnapshot(user, query.data)));
  } catch (error) {
    return authFailure(error);
  }
}
export const GET = (request: NextRequest) => handle(request, false);
export const POST = (request: NextRequest) => handle(request, true);
