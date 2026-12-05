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
import type { LocationShareItem } from "@/types/phase4";

const locationActionSchema = z.discriminatedUnion("action", [
  z
    .object({
      action: z.literal("start"),
      purpose: z.enum(["trusted_contact", "walking_buddy", "sos"]).default("trusted_contact"),
      durationMinutes: z.number().int().min(5).max(480).default(15),
      recipientProfileIds: z.array(z.string().uuid()).default([]),
      recipientContactIds: z.array(z.string().uuid()).default([]),
    })
    .strict(),
  z
    .object({
      action: z.literal("ping"),
      sessionId: z.string().uuid(),
      lat: z.number().min(-90).max(90),
      lng: z.number().min(-180).max(180),
    })
    .strict(),
  z.object({ action: z.literal("stop"), sessionId: z.string().uuid() }).strict(),
  z.object({ action: z.literal("stopAll") }).strict(),
]);

export async function GET(request: NextRequest) {
  try {
    const [activeRes, incomingRes] = await Promise.all([
      backendSessionFetch<LocationShareItem[]>(request, "location-shares/active"),
      backendSessionFetch<LocationShareItem[]>(request, "location-shares/incoming"),
    ]);
    return privateResponse({
      active: activeRes.data,
      incoming: incomingRes.data,
    });
  } catch (error) {
    return authFailure(error);
  }
}

export async function POST(request: NextRequest) {
  try {
    assertSameOrigin(request);
    const parsed = locationActionSchema.safeParse(await readJsonBody(request, 4096));
    if (!parsed.success) throw new AuthError("invalid_request", 400);

    const cmd = parsed.data;
    if (cmd.action === "start") {
      const { data } = await backendSessionFetch<LocationShareItem>(
        request,
        "location-shares",
        {
          method: "POST",
          body: {
            purpose: cmd.purpose,
            duration_minutes: cmd.durationMinutes,
            recipient_profile_ids: cmd.recipientProfileIds,
            recipient_contact_ids: cmd.recipientContactIds,
          },
        },
      );
      return privateResponse({ share: data }, 201);
    }
    if (cmd.action === "ping") {
      const { data } = await backendSessionFetch<LocationShareItem>(
        request,
        `location-shares/${cmd.sessionId}/ping`,
        {
          method: "POST",
          body: { lat: cmd.lat, lng: cmd.lng },
        },
      );
      return privateResponse({ share: data });
    }
    if (cmd.action === "stop") {
      const { data } = await backendSessionFetch<LocationShareItem>(
        request,
        `location-shares/${cmd.sessionId}/stop`,
        { method: "POST" },
      );
      return privateResponse({ share: data });
    }

    const { data } = await backendSessionFetch<{ stopped: number }>(
      request,
      "location-shares/stop-all",
      { method: "POST" },
    );
    return privateResponse(data);
  } catch (error) {
    return authFailure(error);
  }
}
