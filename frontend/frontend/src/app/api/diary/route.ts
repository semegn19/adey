import { NextRequest } from "next/server";
import { z } from "zod";
import {
  assertSameOrigin,
  AuthError,
  authFailure,
  backendSessionFetch,
  forwardReauthHeaders,
  privateResponse,
  readJsonBody,
} from "@/lib/auth-server";
import type { DiaryEntryItem, DiaryExportPayload } from "@/types/phase4";

const diaryInputSchema = z
  .object({
    title: z.string().trim().min(1).max(200),
    narrative: z.string().trim().min(1).max(20_000),
    incident_occurred_at: z.string().datetime().optional().nullable(),
    location_text: z.string().trim().max(300).optional().nullable(),
    category: z.string().trim().max(32).optional().nullable(),
    person: z.string().trim().max(120).optional().nullable(),
    relationship: z.string().trim().max(120).optional().nullable(),
    witnesses: z.string().trim().max(300).optional().nullable(),
    impact: z.string().trim().max(500).optional().nullable(),
    next_steps: z.string().trim().max(500).optional().nullable(),
    tags: z.array(z.string().trim().max(64)).max(20).optional(),
  })
  .strict();

const patchSchema = diaryInputSchema.extend({
  id: z.string().uuid(),
});

export async function GET(request: NextRequest) {
  try {
    if (request.nextUrl.searchParams.get("export") === "1") {
      const { data } = await backendSessionFetch<DiaryExportPayload>(request, "diary/export", {
        headers: forwardReauthHeaders(request),
      });
      return privateResponse({ exportData: data });
    }
    const { data } = await backendSessionFetch<DiaryEntryItem[]>(request, "diary/entries");
    return privateResponse({ entries: data });
  } catch (error) {
    return authFailure(error);
  }
}

export async function POST(request: NextRequest) {
  try {
    assertSameOrigin(request);
    const parsed = diaryInputSchema.safeParse(await readJsonBody(request, 32_768));
    if (!parsed.success) throw new AuthError("invalid_request", 400);

    const { data } = await backendSessionFetch<DiaryEntryItem>(request, "diary/entries", {
      method: "POST",
      body: parsed.data,
    });
    return privateResponse({ entry: data }, 201);
  } catch (error) {
    return authFailure(error);
  }
}

export async function PATCH(request: NextRequest) {
  try {
    assertSameOrigin(request);
    const parsed = patchSchema.safeParse(await readJsonBody(request, 32_768));
    if (!parsed.success) throw new AuthError("invalid_request", 400);

    const { id, ...body } = parsed.data;
    const { data } = await backendSessionFetch<DiaryEntryItem>(
      request,
      `diary/entries/${id}`,
      { method: "PATCH", body },
    );
    return privateResponse({ entry: data });
  } catch (error) {
    return authFailure(error);
  }
}

export async function DELETE(request: NextRequest) {
  try {
    assertSameOrigin(request);
    const id = request.nextUrl.searchParams.get("id")?.trim() || "";
    if (!/^[a-f0-9-]{36}$/iu.test(id)) throw new AuthError("invalid_request", 400);
    await backendSessionFetch<void>(request, `diary/entries/${id}`, {
      method: "DELETE",
    });
    return privateResponse({ deleted: true });
  } catch (error) {
    return authFailure(error);
  }
}
