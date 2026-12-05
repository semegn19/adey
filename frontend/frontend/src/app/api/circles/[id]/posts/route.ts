import { NextRequest } from "next/server";
import { z } from "zod";
import {
  assertSameOrigin,
  AuthError,
  authFailure,
  backendSessionFetch,
  optionalBackendSessionFetch,
  privateResponse,
  readJsonBody,
} from "@/lib/auth-server";
import type { ForumPostItem } from "@/types/phase3";

type Context = { params: Promise<{ id: string }> };

const createPostSchema = z
  .object({
    title: z.string().trim().min(3).max(200),
    body: z.string().trim().min(3).max(10_000),
  })
  .strict();

export async function GET(request: NextRequest, context: Context) {
  try {
    const { id } = await context.params;
    if (!/^[a-f0-9-]{36}$/iu.test(id)) throw new AuthError("invalid_request", 400);
    const limit = Math.min(100, Math.max(1, Number(request.nextUrl.searchParams.get("limit") || 25)));
    const offset = Math.max(0, Number(request.nextUrl.searchParams.get("offset") || 0));
    if (!Number.isFinite(limit) || !Number.isFinite(offset)) {
      throw new AuthError("invalid_request", 400);
    }

    const { data } = await optionalBackendSessionFetch<ForumPostItem[]>(
      request,
      `circles/${id}/posts?limit=${limit}&offset=${offset}`,
    );
    return privateResponse({ posts: data });
  } catch (error) {
    return authFailure(error);
  }
}

export async function POST(request: NextRequest, context: Context) {
  try {
    assertSameOrigin(request);
    const { id } = await context.params;
    if (!/^[a-f0-9-]{36}$/iu.test(id)) throw new AuthError("invalid_request", 400);
    const parsed = createPostSchema.safeParse(await readJsonBody(request, 16_384));
    if (!parsed.success) throw new AuthError("invalid_request", 400);

    const { data } = await backendSessionFetch<ForumPostItem>(
      request,
      `circles/${id}/posts`,
      { method: "POST", body: parsed.data },
    );
    return privateResponse({ post: data }, 201);
  } catch (error) {
    return authFailure(error);
  }
}
