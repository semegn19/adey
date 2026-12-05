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
  PublicOrganizationItem,
  ResourceItem,
  ServiceListingItem,
} from "@/types/phase2";
import type {
  InstitutionAssistanceRequestItem,
  InstitutionProfessionalItem,
  InstitutionSummaryItem,
  PrivateReviewItem,
  StudioEducationalItem,
} from "@/types/phase5";

const institutionActionSchema = z.discriminatedUnion("action", [
  z
    .object({
      action: z.literal("submitReview"),
      orgId: z.string().uuid(),
      serviceListingId: z.string().uuid().optional().nullable(),
      serviceQualityScore: z.number().int().min(1).max(5),
      accessibilityScore: z.number().int().min(1).max(5),
      missingServices: z.array(z.string().trim().max(64)).max(20).optional(),
      accessibilityIssues: z.array(z.string().trim().max(64)).max(20).optional(),
      comment: z.string().trim().max(1500).optional().nullable(),
      escalateToAdmin: z.boolean().optional(),
    })
    .strict(),
  z
    .object({
      action: z.literal("updateRequest"),
      orgId: z.string().uuid(),
      requestId: z.string().uuid(),
      status: z.enum(["submitted", "acknowledged", "in_progress", "closed"]),
    })
    .strict(),
  z
    .object({
      action: z.literal("replyReview"),
      orgId: z.string().uuid(),
      reviewId: z.string().uuid(),
      institutionResponse: z.string().trim().min(2).max(1500),
    })
    .strict(),
  z
    .object({
      action: z.literal("updateListing"),
      orgId: z.string().uuid(),
      listingId: z.string().uuid(),
      operatingHours: z.string().trim().max(200).optional().nullable(),
      acceptsReferrals: z.boolean().optional(),
    })
    .strict(),
  z
    .object({
      action: z.literal("submitListing"),
      orgId: z.string().uuid().optional().nullable(),
      name: z.string().trim().min(2).max(200),
      category: z.enum([
        "one_stop_centre",
        "police",
        "legal",
        "health",
        "shelter",
        "helpline",
        "psychosocial",
        "social",
        "humanitarian",
        "economic",
      ]),
      region: z.string().trim().min(2).max(100),
      zone: z.string().trim().max(100).optional().nullable(),
      woreda: z.string().trim().max(100).optional().nullable(),
      addressText: z.string().trim().max(300).optional().nullable(),
      phoneNumbers: z
        .array(
          z.object({
            label: z.string().trim().min(1).max(64),
            number: z.string().trim().min(3).max(32),
          }),
        )
        .max(10)
        .optional(),
      operatingHours: z.string().trim().max(200).optional().nullable(),
      accessibilityTags: z.array(z.string().trim().max(64)).max(20).optional(),
      sourceProvenance: z.string().trim().min(3).max(255),
    })
    .strict(),
  z
    .object({
      action: z.literal("reviewListing"),
      listingId: z.string().uuid(),
      verificationStatus: z.enum(["pending", "approved", "rejected", "suspended"]),
      acceptsReferrals: z.boolean().default(false),
      availabilityVerified: z.boolean().default(false),
    })
    .strict(),
  z
    .object({
      action: z.literal("submitResource"),
      category: z.enum([
        "emergency_contact",
        "legal",
        "health",
        "emotional",
        "social",
        "financial",
        "other",
      ]),
      title: z.string().trim().min(2).max(200),
      summary: z.string().trim().min(2).max(500),
      body: z.string().trim().min(5).max(10_000),
      contactLabel: z.string().trim().max(64).optional().nullable(),
      contactNumber: z.string().trim().max(32).optional().nullable(),
      externalUrl: z.string().trim().max(500).optional().nullable(),
      tags: z.array(z.string().trim().max(64)).max(15).optional(),
      sourceProvenance: z.string().trim().min(3).max(255),
    })
    .strict(),
  z
    .object({
      action: z.literal("reviewResource"),
      resourceId: z.string().uuid(),
      decision: z.enum(["approved", "needs_correction", "withdrawn"]),
      notes: z.string().trim().max(1000).optional().nullable(),
    })
    .strict(),
  z
    .object({
      action: z.literal("createEducational"),
      mediaType: z.enum(["article", "blog", "video_link", "guide"]).default("article"),
      title: z.string().trim().min(2).max(200),
      summary: z.string().trim().min(2).max(500),
      body: z.string().trim().min(5).max(10_000),
      mediaUrl: z.string().trim().max(500).optional().nullable(),
      tags: z.array(z.string().trim().max(64)).max(15).optional(),
    })
    .strict(),
  z
    .object({
      action: z.literal("reviewEducational"),
      contentId: z.string().uuid(),
      decision: z.enum(["approved", "needs_correction", "unpublished"]),
      notes: z.string().trim().max(1000).optional().nullable(),
    })
    .strict(),
  z
    .object({
      action: z.literal("updateEducational"),
      contentId: z.string().uuid(),
      title: z.string().trim().min(2).max(200).optional(),
      summary: z.string().trim().min(2).max(500).optional(),
      body: z.string().trim().min(5).max(10_000).optional(),
      mediaUrl: z.string().trim().max(500).optional().nullable(),
      tags: z.array(z.string().trim().max(64)).max(15).optional(),
      unpublish: z.boolean().optional(),
    })
    .strict(),
  z
    .object({
      action: z.literal("updateOrgProfile"),
      orgId: z.string().uuid(),
      name: z.string().trim().min(2).max(200).optional(),
      orgType: z
        .enum([
          "one_stop_centre",
          "legal_aid",
          "health_facility",
          "shelter",
          "ngo",
          "police_unit",
          "other",
        ])
        .optional(),
      region: z.string().trim().min(2).max(100).optional(),
      zone: z.string().trim().max(100).optional().nullable(),
      woreda: z.string().trim().max(100).optional().nullable(),
      descriptionEn: z.string().trim().max(2000).optional().nullable(),
      servicesOffered: z.array(z.string().trim().max(64)).max(25).optional(),
      accessibilityTags: z.array(z.string().trim().max(64)).max(25).optional(),
      publicContactInfo: z.record(z.string(), z.unknown()).optional(),
      allowsAssistanceRequests: z.boolean().optional(),
    })
    .strict(),
  z
    .object({
      action: z.literal("registerProfessional"),
      orgId: z.string().uuid(),
      email: z.string().trim().email().max(254).optional().nullable(),
      phone: z.string().trim().max(32).optional().nullable(),
      password: z.string().min(8).max(128),
      displayName: z.string().trim().min(2).max(120),
      pseudonymHandle: z.string().trim().min(3).max(32).optional().nullable(),
      specialty: z.enum([
        "legal",
        "therapist",
        "all_round",
        "financial_advisor",
        "relationship_advisor",
        "children_specialist",
        "tfgbv_advisor",
        "medical",
        "psychological",
        "social_work",
        "shelter_housing",
        "other",
      ]),
      licenseNumberRef: z.string().trim().max(128).optional().nullable(),
      publicContact: z.string().trim().max(200).optional().nullable(),
      locationText: z.string().trim().max(255).optional().nullable(),
      languages: z.array(z.string().trim().max(32)).max(15).optional(),
      bioPublic: z.string().trim().max(1000).optional().nullable(),
    })
    .strict(),
  z
    .object({
      action: z.literal("updateProfessionalProfile"),
      displayName: z.string().trim().min(2).max(120).optional(),
      pseudonymHandle: z.string().trim().min(3).max(32).optional(),
      specialty: z
        .enum([
          "legal",
          "therapist",
          "all_round",
          "financial_advisor",
          "relationship_advisor",
          "children_specialist",
          "tfgbv_advisor",
          "medical",
          "psychological",
          "social_work",
          "shelter_housing",
          "other",
        ])
        .optional(),
      publicContact: z.string().trim().max(200).optional().nullable(),
      locationText: z.string().trim().max(255).optional().nullable(),
      languages: z.array(z.string().trim().max(32)).max(15).optional(),
      licenseNumberRef: z.string().trim().max(128).optional().nullable(),
      bioPublic: z.string().trim().max(1000).optional().nullable(),
    })
    .strict(),
]);

export async function GET(request: NextRequest) {
  try {
    const mode = request.nextUrl.searchParams.get("mode")?.trim();
    if (mode === "studio") {
      const publishedRes = await backendSessionFetch<StudioEducationalItem[]>(
        request,
        "educational?limit=50",
      );
      let reviewQueue: StudioEducationalItem[] = [];
      try {
        const queueRes = await backendSessionFetch<StudioEducationalItem[]>(
          request,
          "verifier/educational",
        );
        reviewQueue = queueRes.data;
      } catch {
        reviewQueue = [];
      }
      return privateResponse({
        published: publishedRes.data,
        reviewQueue,
      });
    }

    if (mode === "professionalMe") {
      const [profRes, eduRes] = await Promise.all([
        backendSessionFetch<InstitutionProfessionalItem>(request, "institution/professional/me"),
        backendSessionFetch<StudioEducationalItem[]>(request, "educational/mine").catch(() => ({
          data: [] as StudioEducationalItem[],
        })),
      ]);
      return privateResponse({
        professional: profRes.data,
        myEducational: eduRes.data,
      });
    }

    if (mode === "verifierQueues") {
      const [listingsRes, resourcesRes] = await Promise.all([
        backendSessionFetch<ServiceListingItem[]>(request, "verifier/listings?status=pending"),
        backendSessionFetch<ResourceItem[]>(request, "verifier/resources?status=pending_review"),
      ]);
      return privateResponse({
        listings: listingsRes.data,
        resources: resourcesRes.data,
      });
    }

    const orgId = request.nextUrl.searchParams.get("orgId")?.trim();
    if (orgId) {
      if (!/^[a-f0-9-]{36}$/iu.test(orgId)) throw new AuthError("invalid_request", 400);
      const [reqRes, revRes, orgRes, listingsPage1, prosRes, myResourcesRes] = await Promise.all([
        backendSessionFetch<InstitutionAssistanceRequestItem[]>(
          request,
          `institution/${orgId}/requests`,
        ),
        backendSessionFetch<PrivateReviewItem[]>(request, `institution/${orgId}/reviews`),
        backendSessionFetch<PublicOrganizationItem>(
          request,
          `institution/${orgId}/profile`,
        ).catch(() => null),
        backendSessionFetch<ServiceListingItem[]>(
          request,
          "directory/listings?limit=200&offset=0",
        ).catch(() => null),
        backendSessionFetch<InstitutionProfessionalItem[]>(
          request,
          `institution/${orgId}/professionals`,
        ).catch(() => null),
        backendSessionFetch<ResourceItem[]>(request, "resources/mine").catch(() => null),
      ]);
      let allListings = listingsPage1?.data ?? [];
      if (allListings.length === 200) {
        const listingsPage2 = await backendSessionFetch<ServiceListingItem[]>(
          request,
          "directory/listings?limit=200&offset=200",
        ).catch(() => null);
        if (listingsPage2?.data?.length) {
          allListings = [...allListings, ...listingsPage2.data];
        }
      }
      return privateResponse({
        requests: reqRes.data,
        reviews: revRes.data,
        organization: orgRes?.data ?? null,
        listings: allListings.filter((item) => item.organization_id === orgId),
        professionals: prosRes?.data ?? [],
        myResources: myResourcesRes?.data ?? [],
      });
    }

    const { data } = await backendSessionFetch<InstitutionSummaryItem[]>(
      request,
      "institution/me",
    );
    return privateResponse({ institutions: data });
  } catch (error) {
    return authFailure(error);
  }
}

export async function POST(request: NextRequest) {
  try {
    assertSameOrigin(request);
    const parsed = institutionActionSchema.safeParse(await readJsonBody(request, 24_576));
    if (!parsed.success) throw new AuthError("invalid_request", 400);

    const cmd = parsed.data;
    if (cmd.action === "submitReview") {
      const { data } = await backendSessionFetch<PrivateReviewItem>(
        request,
        `directory/organizations/${cmd.orgId}/reviews`,
        {
          method: "POST",
          body: {
            ...(cmd.serviceListingId ? { service_listing_id: cmd.serviceListingId } : {}),
            service_quality_score: cmd.serviceQualityScore,
            accessibility_score: cmd.accessibilityScore,
            missing_services: cmd.missingServices ?? [],
            accessibility_issues: cmd.accessibilityIssues ?? [],
            ...(cmd.comment ? { comment: cmd.comment } : {}),
            escalate_to_admin: Boolean(cmd.escalateToAdmin),
          },
        },
      );
      return privateResponse({ review: data }, 201);
    }

    if (cmd.action === "updateRequest") {
      const { data } = await backendSessionFetch<InstitutionAssistanceRequestItem>(
        request,
        `institution/${cmd.orgId}/requests/${cmd.requestId}`,
        {
          method: "PATCH",
          body: { status: cmd.status },
        },
      );
      return privateResponse({ request: data });
    }

    if (cmd.action === "replyReview") {
      const { data } = await backendSessionFetch<PrivateReviewItem>(
        request,
        `institution/${cmd.orgId}/reviews/${cmd.reviewId}/respond`,
        {
          method: "POST",
          body: { institution_response: cmd.institutionResponse },
        },
      );
      return privateResponse({ review: data });
    }

    if (cmd.action === "updateListing") {
      const { data } = await backendSessionFetch<ServiceListingItem>(
        request,
        `institution/${cmd.orgId}/listings/${cmd.listingId}`,
        {
          method: "PATCH",
          body: {
            ...(cmd.operatingHours !== undefined
              ? { operating_hours: cmd.operatingHours }
              : {}),
            ...(cmd.acceptsReferrals !== undefined
              ? { accepts_referrals: cmd.acceptsReferrals }
              : {}),
          },
        },
      );
      return privateResponse({ listing: data });
    }

    if (cmd.action === "submitListing") {
      const { data } = await backendSessionFetch<ServiceListingItem>(
        request,
        "directory/listings/submit",
        {
          method: "POST",
          body: {
            ...(cmd.orgId ? { organization_id: cmd.orgId } : {}),
            name_i18n: { en: cmd.name },
            category: cmd.category,
            region: cmd.region,
            ...(cmd.zone ? { zone: cmd.zone } : {}),
            ...(cmd.woreda ? { woreda: cmd.woreda } : {}),
            ...(cmd.addressText ? { address_text: cmd.addressText } : {}),
            phone_numbers: cmd.phoneNumbers ?? [],
            ...(cmd.operatingHours ? { operating_hours: cmd.operatingHours } : {}),
            accessibility_tags: cmd.accessibilityTags ?? [],
            source_provenance: cmd.sourceProvenance,
          },
        },
      );
      return privateResponse({ listing: data }, 201);
    }

    if (cmd.action === "reviewListing") {
      const { data } = await backendSessionFetch<ServiceListingItem>(
        request,
        `verifier/listings/${cmd.listingId}/review`,
        {
          method: "POST",
          body: {
            verification_status: cmd.verificationStatus,
            accepts_referrals: cmd.acceptsReferrals,
            availability_verified: cmd.availabilityVerified,
          },
        },
      );
      return privateResponse({ listing: data });
    }

    if (cmd.action === "submitResource") {
      const contacts =
        cmd.contactNumber && cmd.contactNumber.trim()
          ? [
              {
                label: cmd.contactLabel?.trim() || "Support desk",
                number: cmd.contactNumber.trim(),
              },
            ]
          : [];
      const externalLinks =
        cmd.externalUrl && cmd.externalUrl.trim()
          ? [{ label: "Reference", url: cmd.externalUrl.trim() }]
          : [];
      const { data } = await backendSessionFetch<ResourceItem>(request, "resources", {
        method: "POST",
        body: {
          category: cmd.category,
          title_i18n: { en: cmd.title },
          summary_i18n: { en: cmd.summary },
          body_i18n: { en: cmd.body },
          contacts,
          external_links: externalLinks,
          tags: cmd.tags ?? [],
          source_provenance: cmd.sourceProvenance,
          source_type: "curated",
        },
      });
      return privateResponse({ resource: data }, 201);
    }

    if (cmd.action === "reviewResource") {
      const { data } = await backendSessionFetch<ResourceItem>(
        request,
        `verifier/resources/${cmd.resourceId}/review`,
        {
          method: "POST",
          body: {
            decision: cmd.decision,
            ...(cmd.notes ? { notes: cmd.notes } : {}),
          },
        },
      );
      return privateResponse({ resource: data });
    }

    if (cmd.action === "createEducational") {
      const { data } = await backendSessionFetch<StudioEducationalItem>(
        request,
        "educational",
        {
          method: "POST",
          body: {
            media_type: cmd.mediaType,
            title_i18n: { en: cmd.title },
            summary_i18n: { en: cmd.summary },
            body_i18n: { en: cmd.body },
            ...(cmd.mediaUrl ? { media_url: cmd.mediaUrl } : {}),
            tags: cmd.tags ?? [],
          },
        },
      );
      return privateResponse({ item: data }, 201);
    }

    if (cmd.action === "reviewEducational") {
      const { data } = await backendSessionFetch<StudioEducationalItem>(
        request,
        `verifier/educational/${cmd.contentId}/review`,
        {
          method: "POST",
          body: {
            decision: cmd.decision,
            ...(cmd.notes ? { notes: cmd.notes } : {}),
          },
        },
      );
      return privateResponse({ item: data });
    }

    if (cmd.action === "updateEducational") {
      const { data } = await backendSessionFetch<StudioEducationalItem>(
        request,
        `educational/${cmd.contentId}`,
        {
          method: "PATCH",
          body: {
            ...(cmd.title !== undefined ? { title_i18n: { en: cmd.title } } : {}),
            ...(cmd.summary !== undefined ? { summary_i18n: { en: cmd.summary } } : {}),
            ...(cmd.body !== undefined ? { body_i18n: { en: cmd.body } } : {}),
            ...(cmd.mediaUrl !== undefined ? { media_url: cmd.mediaUrl } : {}),
            ...(cmd.tags !== undefined ? { tags: cmd.tags } : {}),
            ...(cmd.unpublish !== undefined ? { unpublish: cmd.unpublish } : {}),
          },
        },
      );
      return privateResponse({ item: data });
    }

    if (cmd.action === "updateOrgProfile") {
      const { data } = await backendSessionFetch<PublicOrganizationItem>(
        request,
        `institution/${cmd.orgId}/profile`,
        {
          method: "PATCH",
          body: {
            ...(cmd.name !== undefined ? { name: cmd.name } : {}),
            ...(cmd.orgType !== undefined ? { org_type: cmd.orgType } : {}),
            ...(cmd.region !== undefined ? { region: cmd.region } : {}),
            ...(cmd.zone !== undefined ? { zone: cmd.zone } : {}),
            ...(cmd.woreda !== undefined ? { woreda: cmd.woreda } : {}),
            ...(cmd.descriptionEn !== undefined ? { description_en: cmd.descriptionEn } : {}),
            ...(cmd.servicesOffered !== undefined ? { services_offered: cmd.servicesOffered } : {}),
            ...(cmd.accessibilityTags !== undefined
              ? { accessibility_tags: cmd.accessibilityTags }
              : {}),
            ...(cmd.publicContactInfo !== undefined
              ? { public_contact_info: cmd.publicContactInfo }
              : {}),
            ...(cmd.allowsAssistanceRequests !== undefined
              ? { allows_assistance_requests: cmd.allowsAssistanceRequests }
              : {}),
          },
        },
      );
      return privateResponse({ organization: data });
    }

    if (cmd.action === "registerProfessional") {
      if (!cmd.email && !cmd.phone) throw new AuthError("invalid_request", 400);
      const { data } = await backendSessionFetch<InstitutionProfessionalItem>(
        request,
        `institution/${cmd.orgId}/professionals`,
        {
          method: "POST",
          body: {
            ...(cmd.email ? { email: cmd.email } : {}),
            ...(cmd.phone ? { phone: cmd.phone } : {}),
            password: cmd.password,
            display_name: cmd.displayName,
            ...(cmd.pseudonymHandle ? { pseudonym_handle: cmd.pseudonymHandle } : {}),
            specialty: cmd.specialty,
            ...(cmd.licenseNumberRef ? { license_number_ref: cmd.licenseNumberRef } : {}),
            ...(cmd.publicContact ? { public_contact: cmd.publicContact } : {}),
            ...(cmd.locationText ? { location_text: cmd.locationText } : {}),
            languages: cmd.languages ?? [],
            ...(cmd.bioPublic ? { bio_public: cmd.bioPublic } : {}),
          },
        },
      );
      return privateResponse({ professional: data }, 201);
    }

    if (cmd.action === "updateProfessionalProfile") {
      const { data } = await backendSessionFetch<InstitutionProfessionalItem>(
        request,
        "institution/professional/me",
        {
          method: "PATCH",
          body: {
            ...(cmd.displayName !== undefined ? { display_name: cmd.displayName } : {}),
            ...(cmd.pseudonymHandle !== undefined
              ? { pseudonym_handle: cmd.pseudonymHandle }
              : {}),
            ...(cmd.specialty !== undefined ? { specialty: cmd.specialty } : {}),
            ...(cmd.publicContact !== undefined ? { public_contact: cmd.publicContact } : {}),
            ...(cmd.locationText !== undefined ? { location_text: cmd.locationText } : {}),
            ...(cmd.languages !== undefined ? { languages: cmd.languages } : {}),
            ...(cmd.licenseNumberRef !== undefined
              ? { license_number_ref: cmd.licenseNumberRef }
              : {}),
            ...(cmd.bioPublic !== undefined ? { bio_public: cmd.bioPublic } : {}),
          },
        },
      );
      return privateResponse({ professional: data });
    }

    throw new AuthError("invalid_request", 400);
  } catch (error) {
    return authFailure(error);
  }
}
