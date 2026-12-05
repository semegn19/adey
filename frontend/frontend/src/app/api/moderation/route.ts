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
import type { ModerationCaseItem, PrivateReviewItem } from "@/types/phase5";

const resolveSchema = z
  .object({
    caseId: z.string().uuid(),
    resolution: z.enum(["no_action", "hide_content", "warn", "suspend_7d", "ban"]),
    applyStrike: z.boolean().default(false),
    resolutionNotes: z.string().trim().max(1000).optional().nullable(),
  })
  .strict();

export async function GET(request: NextRequest) {
  try {
    const casesRes = await backendSessionFetch<ModerationCaseItem[]>(
      request,
      "moderator/cases",
    );
    let escalatedReviews: PrivateReviewItem[] = [];
    try {
      const revRes = await backendSessionFetch<PrivateReviewItem[]>(
        request,
        "admin/reviews/escalated",
      );
      escalatedReviews = revRes.data;
    } catch {
      escalatedReviews = [];
    }
    return privateResponse({
      cases: casesRes.data,
      escalatedReviews,
    });
  } catch (error) {
    return authFailure(error);
  }
}

export async function POST(request: NextRequest) {
  try {
    assertSameOrigin(request);
    const parsed = resolveSchema.safeParse(await readJsonBody(request, 8192));
    if (!parsed.success) throw new AuthError("invalid_request", 400);

    const { caseId, resolution, applyStrike, resolutionNotes } = parsed.data;
    const { data } = await backendSessionFetch<ModerationCaseItem>(
      request,
      `moderator/cases/${caseId}/resolve`,
      {
        method: "POST",
        body: {
          resolution,
          apply_strike: applyStrike,
          ...(resolutionNotes ? { resolution_notes: resolutionNotes } : {}),
        },
      },
    );
    return privateResponse({ moderationCase: data });
  } catch (error) {
    return authFailure(error);
  }
}
