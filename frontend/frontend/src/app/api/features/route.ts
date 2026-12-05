import { communityMutate } from "@/lib/community-store";
import { previewEnabled } from "@/lib/preview";
import { randomUUID } from "node:crypto";
import { NextRequest } from "next/server";
import {
  authenticatedSession,
  assertSameOrigin,
  AuthError,
  authFailure,
  privateResponse,
  readBoundedBody,
} from "@/lib/auth-server";
import { consumeAuthLimit } from "@/lib/auth-store";
import { commandEnvelopeSchema } from "@/types/features";
import { getFeatures, updateFeatures } from "@/lib/feature-store";
import { FeatureError } from "@/lib/feature-model";
export async function GET(request: NextRequest) {
  try {
    const current = await authenticatedSession(request);
    if (!current) throw new AuthError("sign_in_required", 401);
    return privateResponse((await getFeatures(current.session.user.id)));
  } catch (e) {
    return authFailure(e);
  }
}
export async function POST(request: NextRequest) {
  try {
    assertSameOrigin(request);
    const current = await authenticatedSession(request);
    if (!current) throw new AuthError("sign_in_required", 401);
    if (!(await consumeAuthLimit(`features:${current.session.user.id}`, 120, 60_000)))
      throw new AuthError("try_later", 429);
    if (
      request.headers.get("content-type")?.split(";")[0] !== "application/json"
    )
      throw new AuthError("json_required", 415);
    let raw: unknown;
    try {
      raw = JSON.parse(
        new TextDecoder().decode(await readBoundedBody(request, 16000)),
      );
    } catch {
      throw new AuthError("invalid_request", 400);
    }
    const parsed = commandEnvelopeSchema.safeParse(raw);
    if (!parsed.success) throw new AuthError("invalid_request", 400);
    const { command, version, requestId } = parsed.data;
    if ((!current.session.user.email?.endsWith("@preview.invalid") || previewEnabled()) && (command.type === "stopSharing" || command.type === "clearData" || (command.type === "permission" && ["sharing", "location"].includes(command.key) && !command.enabled))) {
      (await communityMutate(current.session.user.id, { type: "stopSharing" }, randomUUID()));
    }
    return privateResponse(
      (await updateFeatures(current.session.user.id, command, version, requestId)),
    );
  } catch (e) {
    return authFailure(
      e instanceof FeatureError ? new AuthError(e.code, e.status) : e,
    );
  }
}
