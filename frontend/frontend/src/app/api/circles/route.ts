import { randomUUID } from "node:crypto";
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
import type { CircleItem } from "@/types/phase3";

const circleActionSchema = z.discriminatedUnion("action", [
  z
    .object({
      action: z.literal("create"),
      name: z.string().trim().min(2).max(120),
      description: z.string().trim().max(500).default(""),
      membershipPolicy: z.enum(["open", "approval", "invite"]).default("open"),
    })
    .strict(),
  z.object({ action: z.literal("join"), circleId: z.string().uuid() }).strict(),
  z.object({ action: z.literal("leave"), circleId: z.string().uuid() }).strict(),
  z
    .object({
      action: z.literal("notifications"),
      circleId: z.string().uuid(),
      notificationsEnabled: z.boolean(),
      digestMode: z.enum(["instant", "daily", "muted"]).default("instant"),
    })
    .strict(),
]);

export async function GET(request: NextRequest) {
  try {
    const current = await authenticatedSession(request);
    const language = resolveRequestLang(request, current?.bff?.preferred_lang);
    const { data } = await optionalBackendSessionFetch<CircleItem[]>(
      request,
      `circles?lang=${language}`,
    );
    return privateResponse({ circles: data });
  } catch (error) {
    return authFailure(error);
  }
}

export async function POST(request: NextRequest) {
  try {
    assertSameOrigin(request);
    const parsed = circleActionSchema.safeParse(await readJsonBody(request, 2048));
    if (!parsed.success) throw new AuthError("invalid_request", 400);

    const payload = parsed.data;
    if (payload.action === "create") {
      const current = await authenticatedSession(request);
      const language = resolveRequestLang(request, current?.bff?.preferred_lang);
      const asciiBase = payload.name
        .toLowerCase()
        .replace(/[^a-z0-9]+/g, "-")
        .replace(/^-|-$/g, "")
        .slice(0, 48);
      const suffix = randomUUID().slice(0, 6);
      const slug = asciiBase.length >= 2 ? `${asciiBase}-${suffix}` : `circle-${suffix}`;
      const nameI18n: Record<string, string> = { [language]: payload.name };
      if (language !== "en") nameI18n.en = payload.name;
      const descriptionI18n: Record<string, string> = payload.description
        ? { [language]: payload.description }
        : {};
      const { data } = await backendSessionFetch<CircleItem>(
        request,
        `circles?lang=${language}`,
        {
          method: "POST",
          body: {
            slug,
            name_i18n: nameI18n,
            description_i18n: descriptionI18n,
            membership_policy: payload.membershipPolicy,
            is_public_readable: true,
          },
        },
      );
      return privateResponse({ circle: data }, 201);
    }
    if (payload.action === "join") {
      const { data } = await backendSessionFetch<Record<string, unknown>>(
        request,
        `circles/${payload.circleId}/join`,
        { method: "POST" },
      );
      return privateResponse({ membership: data });
    }
    if (payload.action === "leave") {
      await backendSessionFetch<void>(request, `circles/${payload.circleId}/leave`, {
        method: "POST",
      });
      return privateResponse({ left: true });
    }
    const { data } = await backendSessionFetch<Record<string, unknown>>(
      request,
      `circles/${payload.circleId}/notifications`,
      {
        method: "PATCH",
        body: {
          notifications_enabled: payload.notificationsEnabled,
          digest_mode: payload.digestMode,
        },
      },
    );
    return privateResponse({ membership: data });
  } catch (error) {
    return authFailure(error);
  }
}
