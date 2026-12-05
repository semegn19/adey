import { NextRequest } from "next/server";
import {
  authenticatedSession,
  authFailure,
  backendSessionFetch,
  optionalBackendSessionFetch,
  privateResponse,
  resolveRequestLang,
} from "@/lib/auth-server";
import type {
  EducationalItem,
  ResourceItem,
  ResourcesBundleResponse,
} from "@/types/phase2";

export async function GET(request: NextRequest) {
  try {
    const current = await authenticatedSession(request);
    const language = resolveRequestLang(request, current?.bff?.preferred_lang);
    const category = request.nextUrl.searchParams.get("category")?.trim() || "";
    const tag = request.nextUrl.searchParams.get("tag")?.trim() || "";
    const mediaType = request.nextUrl.searchParams.get("media_type")?.trim() || "";
    const q = request.nextUrl.searchParams.get("q")?.trim() || "";

    const resParams = new URLSearchParams({ lang: language, limit: "150" });
    if (category && category !== "all") resParams.set("category", category);
    if (q) resParams.set("q", q);

    const eduParams = new URLSearchParams({ lang: language, limit: "100" });
    if (tag && tag !== "all") eduParams.set("tag", tag);
    if (mediaType && mediaType !== "all") eduParams.set("media_type", mediaType);
    if (q) eduParams.set("q", q);

    const [resourcesRes, educationalRes] = await Promise.all([
      optionalBackendSessionFetch<ResourceItem[]>(request, `resources?${resParams.toString()}`),
      optionalBackendSessionFetch<EducationalItem[]>(
        request,
        `educational?${eduParams.toString()}`,
      ),
    ]);

    let bookmarkedIds: string[] = [];
    if (current?.bff) {
      try {
        const bmRes = await backendSessionFetch<ResourceItem[]>(
          request,
          `resources/bookmarks?lang=${language}`,
        );
        bookmarkedIds = bmRes.data.map((item) => item.id);
      } catch {
        bookmarkedIds = [];
      }
    }

    return privateResponse<ResourcesBundleResponse>({
      items: resourcesRes.data,
      educational: educationalRes.data,
      bookmarkedIds,
      language,
    });
  } catch (error) {
    return authFailure(error);
  }
}
