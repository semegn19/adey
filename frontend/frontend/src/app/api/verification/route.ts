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
  FaydaDemoStatusResponse,
  VerificationApplicationItem,
} from "@/types/phase5";

const verificationActionSchema = z.discriminatedUnion("action", [
  z
    .object({
      action: z.literal("faydaDemo"),
      verified: z.boolean().default(true),
    })
    .strict(),
  z
    .object({
      action: z.literal("applyProfessional"),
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
      organizationId: z.string().uuid().optional().nullable(),
      displayName: z.string().trim().max(120).optional().nullable(),
      publicContact: z.string().trim().max(200).optional().nullable(),
      locationText: z.string().trim().max(255).optional().nullable(),
      languages: z.array(z.string().trim().max(32)).optional(),
      licenseNumberRef: z.string().trim().max(128).optional().nullable(),
      bioPublic: z.string().trim().max(1000).optional().nullable(),
      verificationContactNotes: z.string().trim().min(3).max(500),
    })
    .strict(),
  z
    .object({
      action: z.literal("applyOrganization"),
      name: z.string().trim().min(2).max(200),
      orgType: z.enum([
        "one_stop_centre",
        "legal_aid",
        "health_facility",
        "shelter",
        "ngo",
        "police_unit",
        "other",
      ]),
      region: z.string().trim().min(2).max(100),
      zone: z.string().trim().max(100).optional().nullable(),
      woreda: z.string().trim().max(100).optional().nullable(),
      publicContactInfo: z.record(z.string(), z.unknown()).optional(),
      verificationContactNotes: z.string().trim().min(3).max(500),
    })
    .strict(),
  z
    .object({
      action: z.literal("review"),
      applicationId: z.string().uuid(),
      decision: z.enum(["in_review", "approved", "rejected", "suspended"]),
      contactChecked: z.boolean().default(false),
      evidenceChecked: z.boolean().default(false),
      decisionNotes: z.string().trim().max(1000).optional().nullable(),
    })
    .strict(),
]);

export async function GET(request: NextRequest) {
  try {
    if (request.nextUrl.searchParams.get("queue") === "1") {
      const { data } = await backendSessionFetch<VerificationApplicationItem[]>(
        request,
        "verifier/applications",
      );
      return privateResponse({ applications: data });
    }
    const { data } = await backendSessionFetch<VerificationApplicationItem[]>(
      request,
      "verification/my-applications",
    );
    return privateResponse({ applications: data });
  } catch (error) {
    return authFailure(error);
  }
}

export async function POST(request: NextRequest) {
  try {
    assertSameOrigin(request);
    const parsed = verificationActionSchema.safeParse(await readJsonBody(request, 16_384));
    if (!parsed.success) throw new AuthError("invalid_request", 400);

    const cmd = parsed.data;
    if (cmd.action === "faydaDemo") {
      const { data } = await backendSessionFetch<FaydaDemoStatusResponse>(
        request,
        "verification/fayda-demo",
        { method: "POST", body: { verified: cmd.verified } },
      );
      return privateResponse({ fayda: data });
    }
    if (cmd.action === "applyProfessional") {
      const { data } = await backendSessionFetch<VerificationApplicationItem>(
        request,
        "verification/apply/professional",
        {
          method: "POST",
          body: {
            specialty: cmd.specialty,
            ...(cmd.organizationId ? { organization_id: cmd.organizationId } : {}),
            ...(cmd.displayName ? { display_name: cmd.displayName } : {}),
            ...(cmd.publicContact ? { public_contact: cmd.publicContact } : {}),
            ...(cmd.locationText ? { location_text: cmd.locationText } : {}),
            ...(cmd.languages?.length ? { languages: cmd.languages } : {}),
            ...(cmd.licenseNumberRef ? { license_number_ref: cmd.licenseNumberRef } : {}),
            ...(cmd.bioPublic ? { bio_public: cmd.bioPublic } : {}),
            verification_contact_notes: cmd.verificationContactNotes,
          },
        },
      );
      return privateResponse({ application: data }, 201);
    }
    if (cmd.action === "applyOrganization") {
      const { data } = await backendSessionFetch<VerificationApplicationItem>(
        request,
        "verification/apply/organization",
        {
          method: "POST",
          body: {
            name: cmd.name,
            org_type: cmd.orgType,
            region: cmd.region,
            ...(cmd.zone ? { zone: cmd.zone } : {}),
            ...(cmd.woreda ? { woreda: cmd.woreda } : {}),
            public_contact_info: cmd.publicContactInfo ?? {},
            verification_contact_notes: cmd.verificationContactNotes,
          },
        },
      );
      return privateResponse({ application: data }, 201);
    }
    if (cmd.action === "review") {
      const { data } = await backendSessionFetch<VerificationApplicationItem>(
        request,
        `verifier/applications/${cmd.applicationId}/review`,
        {
          method: "POST",
          body: {
            decision: cmd.decision,
            contact_checked: cmd.contactChecked,
            evidence_checked: cmd.evidenceChecked,
            ...(cmd.decisionNotes ? { decision_notes: cmd.decisionNotes } : {}),
          },
        },
      );
      return privateResponse({ application: data });
    }
    throw new AuthError("invalid_request", 400);
  } catch (error) {
    return authFailure(error);
  }
}
