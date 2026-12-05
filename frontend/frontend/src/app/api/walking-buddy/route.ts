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
import type {
  SafetyEventItem,
  WalkingBuddyMatchItem,
  WalkingBuddyRequestItem,
} from "@/types/phase4";

const buddyActionSchema = z.discriminatedUnion("action", [
  z
    .object({
      action: z.literal("createRequest"),
      originArea: z.string().trim().min(2).max(120),
      destinationArea: z.string().trim().min(2).max(120),
      departureWindowStart: z.string().datetime(),
      departureWindowEnd: z.string().datetime(),
      details: z.string().trim().max(500).optional(),
    })
    .strict(),
  z
    .object({
      action: z.literal("proposeMatch"),
      myRequestId: z.string().uuid(),
      candidateRequestId: z.string().uuid(),
    })
    .strict(),
  z
    .object({
      action: z.enum(["consent", "checkIn", "cancel", "escalate"]),
      matchId: z.string().uuid(),
    })
    .strict(),
  z
    .object({
      action: z.literal("attachLocation"),
      matchId: z.string().uuid(),
      locationSessionId: z.string().uuid(),
    })
    .strict(),
]);

export async function GET(request: NextRequest) {
  try {
    const requestId = request.nextUrl.searchParams.get("requestId")?.trim() || null;
    if (requestId) {
      if (!/^[a-f0-9-]{36}$/iu.test(requestId)) throw new AuthError("invalid_request", 400);
      const { data } = await backendSessionFetch<WalkingBuddyRequestItem[]>(
        request,
        `walking-buddy/requests/${requestId}/candidates`,
      );
      return privateResponse({ candidates: data });
    }

    const [reqRes, matchRes] = await Promise.all([
      backendSessionFetch<WalkingBuddyRequestItem[]>(request, "walking-buddy/requests"),
      backendSessionFetch<WalkingBuddyMatchItem[]>(request, "walking-buddy/matches"),
    ]);
    return privateResponse({
      requests: reqRes.data,
      matches: matchRes.data,
    });
  } catch (error) {
    return authFailure(error);
  }
}

export async function POST(request: NextRequest) {
  try {
    assertSameOrigin(request);
    const parsed = buddyActionSchema.safeParse(await readJsonBody(request, 4096));
    if (!parsed.success) throw new AuthError("invalid_request", 400);

    const cmd = parsed.data;
    if (cmd.action === "createRequest") {
      const { data } = await backendSessionFetch<WalkingBuddyRequestItem>(
        request,
        "walking-buddy/requests",
        {
          method: "POST",
          body: {
            origin_area: cmd.originArea,
            destination_area: cmd.destinationArea,
            departure_window_start: cmd.departureWindowStart,
            departure_window_end: cmd.departureWindowEnd,
            ...(cmd.details ? { details: cmd.details } : {}),
          },
        },
      );
      return privateResponse({ request: data }, 201);
    }
    if (cmd.action === "proposeMatch") {
      const { data } = await backendSessionFetch<WalkingBuddyMatchItem>(
        request,
        "walking-buddy/matches",
        {
          method: "POST",
          body: {
            my_request_id: cmd.myRequestId,
            candidate_request_id: cmd.candidateRequestId,
          },
        },
      );
      return privateResponse({ match: data }, 201);
    }
    if (cmd.action === "attachLocation") {
      const { data } = await backendSessionFetch<WalkingBuddyMatchItem>(
        request,
        `walking-buddy/matches/${cmd.matchId}/attach-location`,
        {
          method: "POST",
          body: { location_session_id: cmd.locationSessionId },
        },
      );
      return privateResponse({ match: data });
    }

    const suffix =
      cmd.action === "consent"
        ? "consent"
        : cmd.action === "checkIn"
          ? "check-in"
          : cmd.action;
    if (cmd.action === "escalate") {
      const { data } = await backendSessionFetch<SafetyEventItem>(
        request,
        `walking-buddy/matches/${cmd.matchId}/escalate`,
        { method: "POST" },
      );
      return privateResponse({ event: data });
    }
    const { data } = await backendSessionFetch<WalkingBuddyMatchItem>(
      request,
      `walking-buddy/matches/${cmd.matchId}/${suffix}`,
      { method: "POST" },
    );
    return privateResponse({ match: data });
  } catch (error) {
    return authFailure(error);
  }
}
