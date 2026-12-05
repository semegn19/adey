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
  AssessmentBundleResponse,
  AssessmentEvaluateResponse,
  AssessmentTemplate,
  SavedAssessmentItem,
} from "@/types/phase2";

const evaluateSchema = z
  .object({
    answers: z
      .array(
        z
          .object({
            question_id: z.string().trim().min(1).max(64),
            frequency: z.enum(["never", "sometimes", "often", "skipped"]),
          })
          .strict(),
      )
      .min(1)
      .max(50),
    save: z.boolean().default(false),
    context_relation: z
      .enum(["partner", "family", "other", "unspecified"])
      .optional(),
  })
  .strict();

export async function GET(request: NextRequest) {
  try {
    const current = await authenticatedSession(request);
    const language = resolveRequestLang(request, current?.bff?.preferred_lang);

    const templateRes = await optionalBackendSessionFetch<AssessmentTemplate>(
      request,
      `self-assessment/current?lang=${language}`,
    );

    let history: SavedAssessmentItem[] = [];
    if (current?.bff) {
      try {
        const histRes = await backendSessionFetch<SavedAssessmentItem[]>(
          request,
          "self-assessment/history",
        );
        history = histRes.data;
      } catch {
        history = [];
      }
    }

    return privateResponse<AssessmentBundleResponse>({
      template: templateRes.data,
      history,
    });
  } catch (error) {
    return authFailure(error);
  }
}

export async function POST(request: NextRequest) {
  try {
    assertSameOrigin(request);
    const parsed = evaluateSchema.safeParse(await readJsonBody(request, 8192));
    if (!parsed.success) throw new AuthError("invalid_request", 400);

    const current = await authenticatedSession(request);
    const language = resolveRequestLang(request, current?.bff?.preferred_lang);
    const path = `self-assessment/evaluate?lang=${language}`;

    const result = parsed.data.save
      ? await backendSessionFetch<AssessmentEvaluateResponse>(request, path, {
          method: "POST",
          body: parsed.data,
        })
      : await optionalBackendSessionFetch<AssessmentEvaluateResponse>(request, path, {
          method: "POST",
          body: parsed.data,
        });

    return privateResponse(result.data);
  } catch (error) {
    return authFailure(error);
  }
}

export async function DELETE(request: NextRequest) {
  try {
    assertSameOrigin(request);
    const id = request.nextUrl.searchParams.get("id")?.trim() || "";
    if (!/^[a-f0-9-]{36}$/iu.test(id)) {
      throw new AuthError("invalid_request", 400);
    }
    await backendSessionFetch<void>(request, `self-assessment/history/${id}`, {
      method: "DELETE",
    });
    return privateResponse({ deleted: true });
  } catch (error) {
    return authFailure(error);
  }
}
