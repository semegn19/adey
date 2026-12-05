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
import type { ForumCommentItem } from "@/types/phase3";

type Context = { params: Promise<{ id: string }> };

const postMutationSchema = z.discriminatedUnion("action", [
  z
    .object({
      action: z.literal("reply"),
      body: z.string().trim().min(1).max(5000),
      parentCommentId: z.string().uuid().optional().nullable(),
    })
    .strict(),
  z.object({ action: z.literal("like") }).strict(),
  z.object({ action: z.literal("save") }).strict(),
  z
    .object({
      action: z.literal("report"),
      targetType: z.enum(["post", "comment", "circle"]).default("post"),
      targetId: z.string().uuid().optional(),
      reason: z.enum([
        "harassment",
        "doxxing_pii",
        "harmful_advice",
        "self_harm_crisis",
        "spam",
        "other",
      ]),
      details: z.string().trim().max(1000).optional(),
    })
    .strict(),
]);

export async function GET(request: NextRequest, context: Context) {
  try {
    const { id } = await context.params;
    if (!/^[a-f0-9-]{36}$/iu.test(id)) throw new AuthError("invalid_request", 400);
    const { data } = await optionalBackendSessionFetch<ForumCommentItem[]>(
      request,
      `posts/${id}/comments`,
    );
    return privateResponse({ comments: data });
  } catch (error) {
    return authFailure(error);
  }
}

export async function POST(request: NextRequest, context: Context) {
  try {
    assertSameOrigin(request);
    const { id } = await context.params;
    if (!/^[a-f0-9-]{36}$/iu.test(id)) throw new AuthError("invalid_request", 400);
    const parsed = postMutationSchema.safeParse(await readJsonBody(request, 8192));
    if (!parsed.success) throw new AuthError("invalid_request", 400);

    const cmd = parsed.data;
    if (cmd.action === "reply") {
      const { data } = await backendSessionFetch<ForumCommentItem>(
        request,
        `posts/${id}/comments`,
        {
          method: "POST",
          body: {
            body: cmd.body,
            ...(cmd.parentCommentId ? { parent_comment_id: cmd.parentCommentId } : {}),
          },
        },
      );
      return privateResponse({ comment: data }, 201);
    }

    if (cmd.action === "like") {
      const { data } = await backendSessionFetch<{
        post_id: string;
        liked: boolean;
        like_count: number;
      }>(request, `posts/${id}/like`, { method: "POST" });
      return privateResponse(data);
    }

    if (cmd.action === "save") {
      const { data } = await backendSessionFetch<{
        post_id: string;
        saved: boolean;
      }>(request, `posts/${id}/save`, { method: "POST" });
      return privateResponse(data);
    }

    const { data } = await backendSessionFetch<Record<string, unknown>>(request, "reports", {
      method: "POST",
      body: {
        target_type: cmd.targetType,
        target_id: cmd.targetId ?? id,
        reason: cmd.reason,
        ...(cmd.details ? { details: cmd.details } : {}),
      },
    });
    return privateResponse({ report: data }, 201);
  } catch (error) {
    return authFailure(error);
  }
}

export async function DELETE(request: NextRequest, context: Context) {
  try {
    assertSameOrigin(request);
    const { id } = await context.params;
    if (!/^[a-f0-9-]{36}$/iu.test(id)) throw new AuthError("invalid_request", 400);
    const commentId = request.nextUrl.searchParams.get("commentId")?.trim() || null;
    if (commentId && !/^[a-f0-9-]{36}$/iu.test(commentId)) {
      throw new AuthError("invalid_request", 400);
    }

    if (commentId) {
      await backendSessionFetch<void>(request, `posts/${id}/comments/${commentId}`, {
        method: "DELETE",
      });
    } else {
      await backendSessionFetch<void>(request, `posts/${id}`, { method: "DELETE" });
    }
    return privateResponse({ deleted: true });
  } catch (error) {
    return authFailure(error);
  }
}
