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
  MoodCheckInItem,
  SelfCareBundleResponse,
  SelfCareFeedItem,
} from "@/types/phase2";

interface BackendMoodHistoryResponse {
  latest: MoodCheckInItem | null;
  history: MoodCheckInItem[];
}

const moodSchema = z
  .object({
    mood: z.enum(["radiant", "good", "okay", "low", "heavy"]),
    note: z.string().trim().max(500).optional(),
  })
  .strict();

export async function GET(request: NextRequest) {
  try {
    const current = await authenticatedSession(request);
    const language = resolveRequestLang(request, current?.bff?.preferred_lang);
    const feedRes = await optionalBackendSessionFetch<SelfCareFeedItem[]>(
      request,
      `self-care/feed?lang=${language}&limit=20`,
    );

    let latestMood: MoodCheckInItem | null = null;
    let moodHistory: MoodCheckInItem[] = [];
    if (current?.bff) {
      try {
        const moodRes = await backendSessionFetch<BackendMoodHistoryResponse>(
          request,
          "self-care/mood?limit=10",
        );
        latestMood = moodRes.data.latest;
        moodHistory = moodRes.data.history;
      } catch {
        latestMood = null;
        moodHistory = [];
      }
    }

    return privateResponse<SelfCareBundleResponse>({
      feed: feedRes.data,
      latestMood,
      moodHistory,
    });
  } catch (error) {
    return authFailure(error);
  }
}

export async function POST(request: NextRequest) {
  try {
    assertSameOrigin(request);
    const parsed = moodSchema.safeParse(await readJsonBody(request, 2048));
    if (!parsed.success) throw new AuthError("invalid_request", 400);

    const { data } = await backendSessionFetch<MoodCheckInItem>(
      request,
      "self-care/mood",
      {
        method: "POST",
        body: parsed.data,
      },
    );
    return privateResponse({ checkin: data }, 201);
  } catch (error) {
    return authFailure(error);
  }
}
