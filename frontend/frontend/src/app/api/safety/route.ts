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
  IncomingTrustedAlertItem,
  NearbyAlertItem,
  NearbyPresenceItem,
  SafetyEventItem,
} from "@/types/phase4";

const safetyPostSchema = z.discriminatedUnion("action", [
  z
    .object({
      action: z.enum(["sos", "duress"]),
      triggerMethod: z.enum(["button", "voice", "shake"]).default("button"),
      locationSessionId: z.string().uuid().optional().nullable(),
      note: z.string().trim().max(500).optional().nullable(),
      notifyNearbyUsers: z.boolean().optional(),
      nearbyRadiusMeters: z.number().int().min(200).max(3000).optional(),
      lat: z.number().min(-90).max(90).optional(),
      lng: z.number().min(-180).max(180).optional(),
      region: z.string().trim().max(100).optional().nullable(),
    })
    .strict(),
  z.object({ action: z.literal("repeat"), eventId: z.string().uuid() }).strict(),
  z.object({ action: z.literal("acknowledge"), eventId: z.string().uuid() }).strict(),
  z
    .object({
      action: z.enum(["cancel", "false_alarm"]),
      eventId: z.string().uuid(),
      duressPin: z.string().trim().min(4).max(12).optional(),
    })
    .strict(),
  z
    .object({
      action: z.literal("nearbyPresence"),
      isAvailable: z.boolean(),
      lat: z.number().min(-90).max(90).optional(),
      lng: z.number().min(-180).max(180).optional(),
      radiusMeters: z.number().int().min(200).max(3000).optional(),
      durationMinutes: z.number().int().min(5).max(30).optional(),
    })
    .strict(),
  z
    .object({
      action: z.literal("nearbyRespond"),
      deliveryId: z.string().uuid(),
      decision: z.enum(["checking_safely", "calling_helpline", "declined"]),
      agreeLiveDistance: z.boolean().optional(),
    })
    .strict(),
]);

const pinSchema = z
  .object({
    duressPin: z.string().regex(/^\d{4,12}$/u),
    currentPassword: z.string().min(1).max(128),
    currentDuressPin: z.string().regex(/^\d{4,12}$/u).optional(),
  })
  .strict();

export async function GET(request: NextRequest) {
  try {
    if (request.nextUrl.searchParams.get("incoming") === "1") {
      const { data } = await backendSessionFetch<IncomingTrustedAlertItem[]>(
        request,
        "safety/incoming",
      );
      return privateResponse({ incomingAlerts: data });
    }

    if (request.nextUrl.searchParams.get("nearby") === "1") {
      const [presenceRes, alertsRes] = await Promise.allSettled([
        backendSessionFetch<NearbyPresenceItem>(request, "safety/nearby/presence"),
        backendSessionFetch<NearbyAlertItem[]>(request, "safety/nearby/alerts"),
      ]);
      return privateResponse({
        eligible: presenceRes.status === "fulfilled",
        presence: presenceRes.status === "fulfilled" ? presenceRes.value.data : null,
        alerts: alertsRes.status === "fulfilled" ? alertsRes.value.data : [],
      });
    }

    const { data } = await backendSessionFetch<SafetyEventItem[]>(request, "safety/events");
    return privateResponse({ events: data });
  } catch (error) {
    return authFailure(error);
  }
}

export async function POST(request: NextRequest) {
  try {
    assertSameOrigin(request);
    const parsed = safetyPostSchema.safeParse(await readJsonBody(request, 8192));
    if (!parsed.success) throw new AuthError("invalid_request", 400);

    const cmd = parsed.data;
    if (cmd.action === "sos" || cmd.action === "duress") {
      const { data } = await backendSessionFetch<SafetyEventItem>(
        request,
        `safety/${cmd.action}`,
        {
          method: "POST",
          body: {
            trigger_method: cmd.triggerMethod,
            ...(cmd.locationSessionId ? { location_session_id: cmd.locationSessionId } : {}),
            ...(cmd.note ? { note: cmd.note } : {}),
            ...(cmd.notifyNearbyUsers !== undefined
              ? { notify_nearby_users: cmd.notifyNearbyUsers }
              : {}),
            ...(cmd.nearbyRadiusMeters !== undefined
              ? { nearby_radius_meters: cmd.nearbyRadiusMeters }
              : {}),
            ...(cmd.lat !== undefined ? { lat: cmd.lat } : {}),
            ...(cmd.lng !== undefined ? { lng: cmd.lng } : {}),
            ...(cmd.region ? { region: cmd.region } : {}),
          },
        },
      );
      return privateResponse({ event: data }, 201);
    }

    if (cmd.action === "repeat") {
      const { data } = await backendSessionFetch<SafetyEventItem>(
        request,
        `safety/events/${cmd.eventId}/repeat-ping`,
        { method: "POST" },
      );
      return privateResponse({ event: data });
    }

    if (cmd.action === "acknowledge") {
      const { data } = await backendSessionFetch<SafetyEventItem>(
        request,
        `safety/events/${cmd.eventId}/acknowledge`,
        { method: "POST" },
      );
      return privateResponse({ event: data });
    }

    if (cmd.action === "nearbyPresence") {
      const { data } = await backendSessionFetch<NearbyPresenceItem>(
        request,
        "safety/nearby/presence",
        {
          method: "PUT",
          body: {
            is_available: cmd.isAvailable,
            ...(cmd.lat !== undefined ? { lat: cmd.lat } : {}),
            ...(cmd.lng !== undefined ? { lng: cmd.lng } : {}),
            ...(cmd.radiusMeters !== undefined ? { radius_meters: cmd.radiusMeters } : {}),
            ...(cmd.durationMinutes !== undefined
              ? { duration_minutes: cmd.durationMinutes }
              : {}),
          },
        },
      );
      return privateResponse({ presence: data });
    }

    if (cmd.action === "nearbyRespond") {
      const { data } = await backendSessionFetch<NearbyAlertItem>(
        request,
        `safety/nearby/alerts/${cmd.deliveryId}/respond`,
        {
          method: "POST",
          body: {
            action: cmd.decision,
            agree_live_distance: Boolean(cmd.agreeLiveDistance),
          },
        },
      );
      return privateResponse({ alert: data });
    }

    if (cmd.action === "cancel" || cmd.action === "false_alarm") {
      const endpoint = cmd.action === "cancel" ? "cancel" : "false-alarm";
      const { data } = await backendSessionFetch<SafetyEventItem>(
        request,
        `safety/events/${cmd.eventId}/${endpoint}`,
        {
          method: "POST",
          body: cmd.duressPin ? { duress_pin: cmd.duressPin } : undefined,
        },
      );
      return privateResponse({ event: data });
    }
    throw new AuthError("invalid_request", 400);
  } catch (error) {
    return authFailure(error);
  }
}

export async function PUT(request: NextRequest) {
  try {
    assertSameOrigin(request);
    const parsed = pinSchema.safeParse(await readJsonBody(request, 1024));
    if (!parsed.success) throw new AuthError("invalid_request", 400);

    await backendSessionFetch<void>(request, "safety/duress-pin", {
      method: "PUT",
      body: {
        duress_pin: parsed.data.duressPin,
        current_password: parsed.data.currentPassword,
        ...(parsed.data.currentDuressPin
          ? { current_duress_pin: parsed.data.currentDuressPin }
          : {}),
      },
    });
    return privateResponse({ updated: true });
  } catch (error) {
    return authFailure(error);
  }
}
