import { NextRequest } from "next/server";
import { z } from "zod";
import {
  assertSameOrigin,
  authenticatedSession,
  AuthError,
  authFailure,
  backendSessionFetch,
  optionalBackendSessionFetch,
  privateResponse,
  readJsonBody,
  resolveRequestLang,
} from "@/lib/auth-server";
import type { GroupSessionDetail, GroupSessionSummary } from "@/types/phase3";

const sessionActionSchema = z.discriminatedUnion("action", [
  z.object({ action: z.literal("register"), sessionId: z.string().uuid() }).strict(),
  z
    .object({
      action: z.literal("create"),
      title: z.string().trim().min(3).max(120),
      description: z.string().trim().max(2000).optional(),
      scheduledAt: z.string().datetime(),
      durationMins: z.number().int().min(15).max(240).default(60),
      meetingUrl: z.string().url().max(500).refine((s) => s.startsWith("https://")),
      eligibilityPolicy: z
        .enum(["open_registered", "approval_required", "invite_only"])
        .default("open_registered"),
      maxParticipants: z.number().int().min(2).max(200).default(20),
    })
    .strict(),
  z
    .object({
      action: z.literal("manage"),
      sessionId: z.string().uuid(),
      profileId: z.string().uuid(),
      decision: z.enum(["invite", "approve", "remove"]),
    })
    .strict(),
]);

export async function GET(request: NextRequest) {
  try {
    const current = await authenticatedSession(request);
    const language = resolveRequestLang(request, current?.bff?.preferred_lang);
    const id = request.nextUrl.searchParams.get("id")?.trim() || null;
    if (id && !/^[a-f0-9-]{36}$/iu.test(id)) throw new AuthError("invalid_request", 400);

    if (id) {
      const { data: detail } = await optionalBackendSessionFetch<GroupSessionDetail>(
        request,
        `sessions/${id}?lang=${language}`,
      );
      return privateResponse({ detail });
    }

    const { data: sessions } = await optionalBackendSessionFetch<GroupSessionSummary[]>(
      request,
      `sessions?lang=${language}`,
    );
    return privateResponse({ sessions });
  } catch (error) {
    return authFailure(error);
  }
}

export async function POST(request: NextRequest) {
  try {
    assertSameOrigin(request);
    const parsed = sessionActionSchema.safeParse(await readJsonBody(request, 8192));
    if (!parsed.success) throw new AuthError("invalid_request", 400);

    const cmd = parsed.data;
    if (cmd.action === "register") {
      const { data } = await backendSessionFetch<{ session_id: string; status: string }>(
        request,
        `sessions/${cmd.sessionId}/register`,
        { method: "POST" },
      );
      return privateResponse({ registration: data });
    }
    if (cmd.action === "create") {
      const { data } = await backendSessionFetch<GroupSessionDetail>(request, "sessions", {
        method: "POST",
        body: {
          title_i18n: { en: cmd.title },
          description_i18n: cmd.description ? { en: cmd.description } : {},
          scheduled_at: cmd.scheduledAt,
          duration_mins: cmd.durationMins,
          meeting_url: cmd.meetingUrl,
          eligibility_policy: cmd.eligibilityPolicy,
          max_participants: cmd.maxParticipants,
        },
      });
      return privateResponse({ session: data }, 201);
    }

    const { data } = await backendSessionFetch<{ session_id: string; status: string }>(
      request,
      `sessions/${cmd.sessionId}/participants/${cmd.profileId}/manage`,
      { method: "POST", body: { action: cmd.decision } },
    );
    return privateResponse({ result: data });
  } catch (error) {
    return authFailure(error);
  }
}
