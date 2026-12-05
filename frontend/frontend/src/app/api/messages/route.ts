import { NextRequest } from "next/server";
import { z } from "zod";
import {
  assertSameOrigin,
  AuthError,
  authFailure,
  backendSessionFetch,
  privateResponse,
  readJsonBody,
} from "@/lib/auth-server";
import type { ConversationItem, PrivateMessageItem } from "@/types/phase3";

const msgActionSchema = z.discriminatedUnion("action", [
  z
    .object({
      action: z.literal("start"),
      targetProfileId: z.string().uuid().optional(),
      organizationId: z.string().uuid().optional(),
      initialMessage: z.string().trim().min(1).max(4000).optional(),
    })
    .strict()
    .refine((d) => Boolean(d.targetProfileId || d.organizationId), {
      message: "targetProfileId or organizationId required",
    }),
  z
    .object({
      action: z.literal("accept"),
      conversationId: z.string().uuid(),
    })
    .strict(),
  z
    .object({
      action: z.literal("decline"),
      conversationId: z.string().uuid(),
    })
    .strict(),
  z
    .object({
      action: z.literal("leave"),
      conversationId: z.string().uuid(),
    })
    .strict(),
  z
    .object({
      action: z.literal("send"),
      conversationId: z.string().uuid(),
      body: z.string().trim().min(1).max(4000),
    })
    .strict(),
  z
    .object({
      action: z.literal("report"),
      messageId: z.string().uuid(),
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

export async function GET(request: NextRequest) {
  try {
    const conversationId = request.nextUrl.searchParams.get("conversationId")?.trim() || null;
    if (conversationId && !/^[a-f0-9-]{36}$/iu.test(conversationId)) {
      throw new AuthError("invalid_request", 400);
    }

    const { data: conversations } = await backendSessionFetch<ConversationItem[]>(
      request,
      "conversations",
    );

    let messages: PrivateMessageItem[] = [];
    if (conversationId) {
      const conv = conversations.find((c) => c.id === conversationId);
      if (conv && conv.status === "active") {
        const res = await backendSessionFetch<PrivateMessageItem[]>(
          request,
          `conversations/${conversationId}/messages`,
        );
        messages = res.data;
      }
    }

    return privateResponse({ conversations, messages });
  } catch (error) {
    return authFailure(error);
  }
}

export async function POST(request: NextRequest) {
  try {
    assertSameOrigin(request);
    const parsed = msgActionSchema.safeParse(await readJsonBody(request, 8192));
    if (!parsed.success) throw new AuthError("invalid_request", 400);

    const cmd = parsed.data;
    if (cmd.action === "start") {
      const { data } = await backendSessionFetch<ConversationItem>(request, "conversations", {
        method: "POST",
        body: {
          ...(cmd.targetProfileId ? { target_profile_id: cmd.targetProfileId } : {}),
          ...(cmd.organizationId ? { organization_id: cmd.organizationId } : {}),
          ...(cmd.initialMessage ? { initial_message: cmd.initialMessage } : {}),
        },
      });
      return privateResponse({ conversation: data }, 201);
    }
    if (cmd.action === "accept" || cmd.action === "decline") {
      const { data } = await backendSessionFetch<ConversationItem>(
        request,
        `conversations/${cmd.conversationId}/${cmd.action}`,
        { method: "POST" },
      );
      return privateResponse({ conversation: data });
    }
    if (cmd.action === "leave") {
      await backendSessionFetch<void>(request, `conversations/${cmd.conversationId}/leave`, {
        method: "POST",
      });
      return privateResponse({ left: true });
    }
    if (cmd.action === "send") {
      const { data } = await backendSessionFetch<PrivateMessageItem>(
        request,
        `conversations/${cmd.conversationId}/messages`,
        { method: "POST", body: { body: cmd.body } },
      );
      return privateResponse({ message: data }, 201);
    }

    const { data } = await backendSessionFetch<Record<string, unknown>>(request, "reports", {
      method: "POST",
      body: {
        target_type: "message",
        target_id: cmd.messageId,
        reason: cmd.reason,
        ...(cmd.details ? { details: cmd.details } : {}),
      },
    });
    return privateResponse({ report: data }, 201);
  } catch (error) {
    return authFailure(error);
  }
}

export async function DELETE(request: NextRequest) {
  try {
    assertSameOrigin(request);
    const conversationId = request.nextUrl.searchParams.get("conversationId")?.trim() || "";
    const messageId = request.nextUrl.searchParams.get("messageId")?.trim() || "";
    if (!/^[a-f0-9-]{36}$/iu.test(conversationId) || !/^[a-f0-9-]{36}$/iu.test(messageId)) {
      throw new AuthError("invalid_request", 400);
    }
    await backendSessionFetch<void>(
      request,
      `conversations/${conversationId}/messages/${messageId}`,
      { method: "DELETE" },
    );
    return privateResponse({ deleted: true });
  } catch (error) {
    return authFailure(error);
  }
}
