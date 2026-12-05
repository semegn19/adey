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
import type { Place } from "@/types/community";

const cache = new Map<
  string,
  { places: Place[]; fetchedAt: number; source: "OpenStreetMap" }
>();
const querySchema = z
  .object({
    lat: z.coerce.number().min(-90).max(90),
    lng: z.coerce.number().min(-180).max(180),
  })
  .strict();
const elementSchema = z.object({
  type: z.enum(["node", "way", "relation"]),
  id: z.number(),
  lat: z.number().optional(),
  lon: z.number().optional(),
  center: z.object({ lat: z.number(), lon: z.number() }).optional(),
  tags: z.record(z.string(), z.string()).default({}),
});
function buildOsmAddress(tags: Record<string, string>): string {
  if (tags["addr:full"]?.trim()) return tags["addr:full"].trim();
  const rawParts = [
    tags["addr:housenumber"],
    tags["addr:street"],
    tags["addr:suburb"] ||
      tags["addr:quarter"] ||
      tags["addr:neighbourhood"] ||
      tags["addr:place"] ||
      tags["addr:hamlet"] ||
      tags["addr:locality"],
    tags["addr:subcity"] ||
      tags["addr:district"] ||
      tags["addr:city"] ||
      tags["addr:town"] ||
      tags["addr:village"] ||
      tags["is_in:city"] ||
      tags["addr:county"],
    tags["addr:state"] || tags["is_in:state"] || tags["is_in"],
  ];
  const deduped: string[] = [];
  for (const part of rawParts) {
    const clean = part?.trim();
    if (!clean) continue;
    if (!deduped.some((existing) => existing.toLowerCase() === clean.toLowerCase())) {
      deduped.push(clean);
    }
  }
  return deduped.join(", ");
}

function bboxForRadius(lat: number, lng: number, radiusMeters: number): string {
  const latDelta = radiusMeters / 111_320;
  const lngDelta =
    radiusMeters / Math.max(111_320 * Math.cos((lat * Math.PI) / 180), 20_000);
  const south = Math.max(-90, lat - latDelta).toFixed(4);
  const north = Math.min(90, lat + latDelta).toFixed(4);
  const west = Math.max(-180, lng - lngDelta).toFixed(4);
  const east = Math.min(180, lng + lngDelta).toFixed(4);
  return `${south},${west},${north},${east}`;
}

async function queryOverpass(
  endpoint: string,
  lat: number,
  lng: number,
  radiusMeters: number,
): Promise<z.infer<typeof elementSchema>[] | undefined> {
  const box = bboxForRadius(lat, lng, radiusMeters);
  const query = `[out:json][timeout:12];(nwr["amenity"="hospital"](${box});nwr["amenity"="clinic"](${box});nwr["amenity"="police"](${box});nwr["social_facility"="outreach"](${box}););out center tags 200;`;
  try {
    const response = await fetch(endpoint, {
      method: "POST",
      body: new URLSearchParams({ data: query }),
      headers: {
        "User-Agent":
          "Adey/1.0 (https://github.com/welu2/adey; nearby public services)",
        Accept: "application/json",
      },
      signal: AbortSignal.timeout(12000),
      cache: "no-store",
    });
    if (!response.ok) return undefined;
    const raw = JSON.parse(
      new TextDecoder().decode(await readBoundedBody(response, 2000000)),
    );
    const parsed = z
      .object({
        elements: z.array(elementSchema),
        remark: z.string().optional(),
      })
      .parse(raw);
    if (raw.remark) return undefined;
    return parsed.elements;
  } catch {
    /* The provider may be unavailable; never invent fallback places. */
    return undefined;
  }
}

export async function GET(request: NextRequest) {
  try {
    const current = await authenticatedSession(request);
    if (!current) throw new AuthError("sign_in_required", 401);
    if (!(await consumeAuthLimit(`places:${current.session.user.id}`, 20, 60000)))
      throw new AuthError("try_later", 429);
    const parsed = querySchema.safeParse(
      Object.fromEntries(request.nextUrl.searchParams),
    );
    if (!parsed.success) throw new AuthError("invalid_request", 400);
    // Only a rounded search area goes to the provider; never a person's exact GPS fix.
    const lat = Number(parsed.data.lat.toFixed(2)),
      lng = Number(parsed.data.lng.toFixed(2)),
      key = `${lat.toFixed(2)},${lng.toFixed(2)}`;
    const saved = cache.get(key);
    if (saved && saved.fetchedAt > Date.now() - 600000)
      return privateResponse(saved);
    const endpoints = Array.from(
      new Set(
        [
          process.env.ADEY_OVERPASS_URL?.trim(),
          "https://overpass.openstreetmap.fr/api/interpreter",
          "https://overpass-api.de/api/interpreter",
          "https://overpass.private.coffee/api/interpreter",
        ].filter((u): u is string => {
          if (!u) return false;
          try {
            return new URL(u).protocol === "https:";
          } catch {
            return false;
          }
        }),
      ),
    );
    if (endpoints.length === 0)
      throw new AuthError("map_service_unavailable", 503);
    let elements: z.infer<typeof elementSchema>[] | undefined;
    for (const endpoint of endpoints) {
      let endpointHit: z.infer<typeof elementSchema>[] | undefined;
      for (const radiusMeters of [5000, 25000]) {
        const hit = await queryOverpass(endpoint, lat, lng, radiusMeters);
        if (hit === undefined) {
          endpointHit = undefined;
          break;
        }
        endpointHit = hit;
        if (endpointHit.length > 0) break;
      }
      if (endpointHit !== undefined) {
        elements = endpointHit;
        break;
      }
    }
    if (!elements) throw new AuthError("map_service_unavailable", 503);
    const places: Place[] = elements.flatMap((e) => {
      const lat = e.lat ?? e.center?.lat,
        lng = e.lon ?? e.center?.lon;
      if (lat === undefined || lng === undefined) return [];
      const tags = e.tags;
      const kind: Place["kind"] =
        tags.amenity === "police"
          ? "police"
          : tags.amenity === "hospital"
            ? "hospital"
            : tags.amenity === "clinic"
              ? "clinic"
              : "support";
      return [
        {
          id: `${e.type}/${e.id}`,
          name: tags.name || tags["name:en"] || "",
          kind,
          lat,
          lng,
          address: buildOsmAddress(tags),
          phone: tags["contact:phone"] || tags.phone || "",
          hours: tags.opening_hours || "",
          source: `https://www.openstreetmap.org/${e.type}/${e.id}`,
        },
      ];
    });
    const result = {
      places,
      fetchedAt: Date.now(),
      source: "OpenStreetMap" as const,
    };
    if (cache.size >= 100) cache.delete(cache.keys().next().value!);
    cache.set(key, result);
    return privateResponse(result);
  } catch (error) {
    return authFailure(error);
  }
}
