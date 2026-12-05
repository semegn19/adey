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
  resolveRequestLang,
} from "@/lib/auth-server";
import type {
  RagBundleResponse,
  RagChatResponse,
  RagConversationDetail,
  RagConversationSummary,
} from "@/types/phase2";

const chatSchema = z
  .object({
    message: z.string().trim().min(1).max(2000),
    conversation_id: z.string().uuid().nullish(),
    lang: z.enum(["en", "am", "om", "ti", "so"]).optional(),
    region: z.string().trim().max(100).optional(),
    save_history: z.boolean().default(true),
    include_audio: z.boolean().default(false),
  })
  .strict();

export async function GET(request: NextRequest) {
  try {
    const requestedId = request.nextUrl.searchParams.get("conversationId")?.trim() || null;
    if (requestedId && !/^[a-f0-9-]{36}$/iu.test(requestedId)) {
      throw new AuthError("invalid_request", 400);
    }
    const { data: conversations } = await backendSessionFetch<RagConversationSummary[]>(
      request,
      "rag/conversations?limit=25",
    );

    const targetId =
      requestedId ??
      (request.nextUrl.searchParams.get("fresh") === "1" ? null : conversations[0]?.id ?? null);

    let activeConversation: RagConversationDetail | null = null;
    if (targetId) {
      try {
        const detail = await backendSessionFetch<RagConversationDetail>(
          request,
          `rag/conversations/${targetId}`,
        );
        activeConversation = detail.data;
      } catch {
        activeConversation = null;
      }
    }

    return privateResponse<RagBundleResponse>({
      conversations,
      activeConversation,
    });
  } catch (error) {
    return authFailure(error);
  }
}

export async function POST(request: NextRequest) {
  try {
    assertSameOrigin(request);
    const parsed = chatSchema.safeParse(await readJsonBody(request, 8192));
    if (!parsed.success) throw new AuthError("invalid_request", 400);

    const current = await authenticatedSession(request);
    const language = resolveRequestLang(request, current?.bff?.preferred_lang);
    const body = {
      message: parsed.data.message,
      conversation_id: parsed.data.conversation_id ?? null,
      lang: parsed.data.lang ?? language,
      ...(parsed.data.region ? { region: parsed.data.region } : {}),
      save_history: parsed.data.save_history,
      include_audio: parsed.data.include_audio,
    };

    const { data } = await backendSessionFetch<RagChatResponse>(request, "rag/chat", {
      method: "POST",
      body,
      timeoutMs: 45_000,
    });

    return privateResponse(data);
  } catch (error) {
    return authFailure(error);
  }
}

export async function DELETE(request: NextRequest) {
  try {
    assertSameOrigin(request);
    const id = request.nextUrl.searchParams.get("conversationId")?.trim() || null;
    if (id && !/^[a-f0-9-]{36}$/iu.test(id)) {
      throw new AuthError("invalid_request", 400);
    }
    if (id) {
      await backendSessionFetch<void>(request, `rag/conversations/${id}`, {
        method: "DELETE",
      });
      return privateResponse({ deleted: true });
    }
    await backendSessionFetch<{ deleted_conversations: number }>(
      request,
      "rag/conversations",
      { method: "DELETE" },
    );
    return privateResponse({ deleted: true });
  } catch (error) {
    return authFailure(error);
  }
}
