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
import type {
  AssistanceRequestResponse,
  PublicOrganizationItem,
  ServiceListingItem,
} from "@/types/phase2";
import type { AssistanceRequestSummaryItem } from "@/types/phase5";

const assistanceSchema = z
  .object({
    organizationId: z.string().uuid(),
    serviceListingId: z.string().uuid().optional().nullable(),
    helpCategory: z
      .enum([
        "physical_violence",
        "sexual_violence",
        "emotional_abuse",
        "economic_abuse",
        "digital_tfgbv",
        "harmful_practices",
        "legal_aid",
        "medical_support",
        "safe_shelter",
        "psychosocial",
        "other",
      ])
      .optional()
      .nullable(),
    contactInfo: z.string().trim().max(255).optional().nullable(),
    note: z.string().trim().max(1500).optional().nullable(),
  })
  .strict();

export async function GET(request: NextRequest) {
  try {
    if (request.nextUrl.searchParams.get("myRequests") === "1") {
      const { data } = await backendSessionFetch<AssistanceRequestSummaryItem[]>(
        request,
        "directory/assistance-requests/me",
      );
      return privateResponse({ requests: data });
    }

    const current = await authenticatedSession(request);
    const language = resolveRequestLang(request, current?.bff?.preferred_lang);

    const orgId = request.nextUrl.searchParams.get("orgId")?.trim();
    if (orgId) {
      if (!/^[a-f0-9-]{36}$/iu.test(orgId)) throw new AuthError("invalid_request", 400);
      const { data } = await optionalBackendSessionFetch<PublicOrganizationItem>(
        request,
        `directory/organizations/${orgId}?lang=${encodeURIComponent(language)}`,
      );
      return privateResponse({ organization: data });
    }

    if (request.nextUrl.searchParams.get("organizations") === "1") {
      const params = new URLSearchParams({ lang: language, limit: "100" });
      for (const key of ["org_type", "region", "q"]) {
        const value = request.nextUrl.searchParams.get(key)?.trim();
        if (value) params.set(key, value);
      }
      const { data } = await optionalBackendSessionFetch<PublicOrganizationItem[]>(
        request,
        `directory/organizations?${params.toString()}`,
      );
      return privateResponse({ organizations: data });
    }
    const rawLimit = Number(request.nextUrl.searchParams.get("limit") ?? "200");
    const safeLimit =
      Number.isFinite(rawLimit) && rawLimit >= 1 && rawLimit <= 200
        ? String(Math.floor(rawLimit))
        : "200";
    const params = new URLSearchParams({ lang: language, limit: safeLimit });

    for (const key of ["region", "zone", "category", "accepts_referrals", "lat", "lng", "radius_km"]) {
      const value = request.nextUrl.searchParams.get(key)?.trim();
      if (value) params.set(key, value);
    }

    const { data } = await optionalBackendSessionFetch<ServiceListingItem[]>(
      request,
      `directory/listings?${params.toString()}`,
    );
    return privateResponse({ listings: data });
  } catch (error) {
    return authFailure(error);
  }
}

export async function POST(request: NextRequest) {
  try {
    assertSameOrigin(request);
    const parsed = assistanceSchema.safeParse(await readJsonBody(request, 8192));
    if (!parsed.success) throw new AuthError("invalid_request", 400);

    const { organizationId, serviceListingId, helpCategory, contactInfo, note } = parsed.data;

    const { data } = await optionalBackendSessionFetch<AssistanceRequestResponse>(
      request,
      `directory/organizations/${organizationId}/request-assistance`,
      {
        method: "POST",
        body: {
          service_listing_id: serviceListingId ?? null,
          ...(helpCategory ? { help_category: helpCategory } : {}),
          contact_info: contactInfo?.trim() || null,
          note: note?.trim() || null,
        },
      },
    );

    return privateResponse(data, 201);
  } catch (error) {
    return authFailure(error);
  }
}
