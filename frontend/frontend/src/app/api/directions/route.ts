import { NextRequest } from "next/server";
import { z } from "zod";
import {
  authenticatedSession,
  AuthError,
  authFailure,
  privateResponse,
  readBoundedBody,
} from "@/lib/auth-server";
import { consumeAuthLimit } from "@/lib/auth-store";
import type { DirectionStep, DirectionsResponse } from "@/types/community";

const querySchema = z
  .object({
    fromLat: z.coerce.number().min(-90).max(90),
    fromLng: z.coerce.number().min(-180).max(180),
    toLat: z.coerce.number().min(-90).max(90),
    toLng: z.coerce.number().min(-180).max(180),
    mode: z.enum(["walking", "driving"]).default("walking"),
  })
  .strict();

const osrmResponseSchema = z.object({
  code: z.string(),
  routes: z
    .array(
      z.object({
        distance: z.number(),
        duration: z.number(),
        geometry: z.object({
          type: z.literal("LineString"),
          coordinates: z.array(z.tuple([z.number(), z.number()])).min(2),
        }),
        legs: z
          .array(
            z.object({
              steps: z.array(
                z.object({
                  distance: z.number().default(0),
                  duration: z.number().default(0),
                  name: z.string().default(""),
                  maneuver: z
                    .object({
                      type: z.string().default("continue"),
                      modifier: z.string().optional(),
                    })
                    .default({ type: "continue" }),
                }),
              ),
            }),
          )
          .default([]),
      }),
    )
    .default([]),
});

function haversineMeters(
  a: { lat: number; lng: number },
  b: { lat: number; lng: number },
): number {
  const rad = Math.PI / 180;
  const dLat = (b.lat - a.lat) * rad;
  const dLng = (b.lng - a.lng) * rad;
  const s =
    Math.sin(dLat / 2) ** 2 +
    Math.cos(a.lat * rad) * Math.cos(b.lat * rad) * Math.sin(dLng / 2) ** 2;
  return 6371000 * 2 * Math.atan2(Math.sqrt(s), Math.sqrt(1 - s));
}

function compassDirection(
  from: { lat: number; lng: number },
  to: { lat: number; lng: number },
): string {
  const rad = Math.PI / 180;
  const y = Math.sin((to.lng - from.lng) * rad) * Math.cos(to.lat * rad);
  const x =
    Math.cos(from.lat * rad) * Math.sin(to.lat * rad) -
    Math.sin(from.lat * rad) *
      Math.cos(to.lat * rad) *
      Math.cos((to.lng - from.lng) * rad);
  const deg = ((Math.atan2(y, x) * 180) / Math.PI + 360) % 360;
  const dirs = [
    "north",
    "northeast",
    "east",
    "southeast",
    "south",
    "southwest",
    "west",
    "northwest",
  ];
  return dirs[Math.round(deg / 45) % 8] ?? "north";
}

function formatManeuver(type: string, modifier?: string, road?: string): string {
  const cleanRoad = road?.trim() ? ` on ${road.trim()}` : "";
  const cleanMod = modifier ? modifier.replace(/_/g, " ") : "";
  switch (type) {
    case "depart":
      return `Head ${cleanMod || "forward"}${cleanRoad}`;
    case "arrive":
      return "Arrive at support center";
    case "turn":
    case "end of road":
    case "continue":
      return `${cleanMod ? `Turn ${cleanMod}` : "Continue"}${cleanRoad}`;
    case "new name":
      return `Continue${cleanRoad}`;
    case "roundabout":
    case "rotary":
      return `Take roundabout${cleanRoad}`;
    case "merge":
      return `Merge${cleanMod ? ` ${cleanMod}` : ""}${cleanRoad}`;
    case "fork":
      return `Keep ${cleanMod || "straight"}${cleanRoad}`;
    default:
      return `Continue${cleanRoad}`;
  }
}

async function queryRoutingEndpoint(
  url: string,
): Promise<z.infer<typeof osrmResponseSchema> | undefined> {
  try {
    const response = await fetch(url, {
      headers: {
        "User-Agent": "Adey/1.0 (in-app private directions proxy)",
        Accept: "application/json",
      },
      signal: AbortSignal.timeout(8000),
      cache: "no-store",
    });
    if (!response.ok) return undefined;
    const raw = JSON.parse(
      new TextDecoder().decode(await readBoundedBody(response, 1000000)),
    );
    const parsed = osrmResponseSchema.safeParse(raw);
    if (!parsed.success || parsed.data.code !== "Ok" || parsed.data.routes.length === 0) {
      return undefined;
    }
    return parsed.data;
  } catch {
    return undefined;
  }
}

export async function GET(request: NextRequest) {
  try {
    const current = await authenticatedSession(request);
    if (!current) throw new AuthError("sign_in_required", 401);
    if (!(await consumeAuthLimit(`directions:${current.session.user.id}`, 30, 60000))) {
      throw new AuthError("try_later", 429);
    }

    const parsed = querySchema.safeParse(
      Object.fromEntries(request.nextUrl.searchParams),
    );
    if (!parsed.success) throw new AuthError("invalid_request", 400);

    const { fromLat, fromLng, toLat, toLng, mode } = parsed.data;
    const coords = `${fromLng.toFixed(6)},${fromLat.toFixed(6)};${toLng.toFixed(6)},${toLat.toFixed(6)}`;
    const params = "overview=full&geometries=geojson&steps=true";

    const candidateUrls =
      mode === "walking"
        ? [
            `https://routing.openstreetmap.de/routed-foot/route/v1/foot/${coords}?${params}`,
            `https://router.project-osrm.org/route/v1/foot/${coords}?${params}`,
          ]
        : [
            `https://routing.openstreetmap.de/routed-car/route/v1/driving/${coords}?${params}`,
            `https://router.project-osrm.org/route/v1/driving/${coords}?${params}`,
          ];

    const customBase = process.env.ADEY_OSRM_URL?.trim();
    if (customBase) {
      const profile = mode === "walking" ? "foot" : "driving";
      candidateUrls.unshift(`${customBase.replace(/\/$/, "")}/route/v1/${profile}/${coords}?${params}`);
    }

    let routed: z.infer<typeof osrmResponseSchema> | undefined;
    for (const candidate of candidateUrls) {
      if (new URL(candidate).protocol !== "https:") continue;
      routed = await queryRoutingEndpoint(candidate);
      if (routed) break;
    }

    if (routed && routed.routes[0]) {
      const route = routed.routes[0];
      const geometry: [number, number][] = route.geometry.coordinates.map(
        ([lng, lat]) => [lat, lng],
      );
      const rawSteps = route.legs.flatMap((leg) => leg.steps);
      const steps: DirectionStep[] = rawSteps
        .filter((s) => s.distance > 0 || s.maneuver.type === "arrive")
        .map((s) => ({
          instruction: formatManeuver(s.maneuver.type, s.maneuver.modifier, s.name),
          road: s.name.trim(),
          distanceMeters: Math.round(s.distance),
          durationSeconds: Math.round(s.duration),
        }));
      const result: DirectionsResponse = {
        mode,
        distanceMeters: Math.round(route.distance),
        durationSeconds: Math.round(route.duration),
        geometry,
        steps,
        fallback: false,
      };
      return privateResponse(result);
    }

    // Honest offline/fallback path computed entirely on our server when routing upstream is unavailable
    const dist = Math.round(
      haversineMeters({ lat: fromLat, lng: fromLng }, { lat: toLat, lng: toLng }),
    );
    const speedMps = mode === "walking" ? 1.35 : 8.5;
    const duration = Math.max(60, Math.round(dist / speedMps));
    const heading = compassDirection(
      { lat: fromLat, lng: fromLng },
      { lat: toLat, lng: toLng },
    );
    const fallbackResult: DirectionsResponse = {
      mode,
      distanceMeters: dist,
      durationSeconds: duration,
      geometry: [
        [fromLat, fromLng],
        [toLat, toLng],
      ],
      steps: [
        {
          instruction: `Head ${heading} directly toward the support center`,
          road: "",
          distanceMeters: dist,
          durationSeconds: duration,
        },
        {
          instruction: "Arrive at support center",
          road: "",
          distanceMeters: 0,
          durationSeconds: 0,
        },
      ],
      fallback: true,
    };
    return privateResponse(fallbackResult);
  } catch (error) {
    return authFailure(error);
  }
}
