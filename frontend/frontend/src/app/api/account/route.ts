import { NextRequest } from "next/server";
import { z } from "zod";
import {
  assertSameOrigin,
  authenticatedSession,
  AuthError,
  authFailure,
  backendSessionFetch,
  clearSessionCookie,
  forwardReauthHeaders,
  privateResponse,
  readJsonBody,
} from "@/lib/auth-server";
import { authDatabase, deleteBffSession } from "@/lib/auth-store";
import type { AccountProfileSnapshot, UserDataExportPayload } from "@/types/phase5";

const updateProfileSchema = z
  .object({
    pseudonymHandle: z
      .string()
      .trim()
      .min(3)
      .max(32)
      .regex(/^[a-zA-Z0-9_-]+$/u)
      .optional(),
    avatarSeed: z.string().trim().min(1).max(64).optional(),
    bio: z.string().trim().max(280).optional().nullable(),
  })
  .strict();

const deleteAccountSchema = z
  .object({
    currentPassword: z.string().min(1).max(128),
  })
  .strict();

export async function GET(request: NextRequest) {
  try {
    if (request.nextUrl.searchParams.get("export") === "1") {
      const { data } = await backendSessionFetch<UserDataExportPayload>(request, "me/export", {
        headers: forwardReauthHeaders(request),
      });
      return privateResponse({ exportData: data });
    }
    const [accRes, profRes] = await Promise.all([
      backendSessionFetch<AccountProfileSnapshot["account"]>(request, "me/account"),
      backendSessionFetch<AccountProfileSnapshot["publicProfile"]>(
        request,
        "me/public-profile",
      ),
    ]);
    return privateResponse({
      account: accRes.data,
      publicProfile: profRes.data,
    });
  } catch (error) {
    return authFailure(error);
  }
}

export async function PATCH(request: NextRequest) {
  try {
    assertSameOrigin(request);
    const parsed = updateProfileSchema.safeParse(await readJsonBody(request, 4096));
    if (!parsed.success) throw new AuthError("invalid_request", 400);

    const { data } = await backendSessionFetch<AccountProfileSnapshot["publicProfile"]>(
      request,
      "me/public-profile",
      {
        method: "PATCH",
        body: {
          ...(parsed.data.pseudonymHandle !== undefined
            ? { pseudonym_handle: parsed.data.pseudonymHandle }
            : {}),
          ...(parsed.data.avatarSeed !== undefined
            ? { avatar_seed: parsed.data.avatarSeed }
            : {}),
          ...(parsed.data.bio !== undefined ? { bio: parsed.data.bio } : {}),
        },
      },
    );
    return privateResponse({ publicProfile: data });
  } catch (error) {
    return authFailure(error);
  }
}

export async function DELETE(request: NextRequest) {
  try {
    assertSameOrigin(request);
    const current = await authenticatedSession(request);
    const reauthHeaders = forwardReauthHeaders(request);
    let currentPassword: string | undefined;
    const hasJsonBody =
      request.headers.get("content-type")?.split(";")[0].trim() === "application/json";
    if (hasJsonBody) {
      const parsed = deleteAccountSchema.safeParse(await readJsonBody(request, 2048));
      if (!parsed.success) throw new AuthError("invalid_request", 400);
      currentPassword = parsed.data.currentPassword;
    } else if (Object.keys(reauthHeaders).length === 0) {
      throw new AuthError("reauth_required", 401);
    }

    await backendSessionFetch<{ deleted: boolean }>(request, "me/account", {
      method: "DELETE",
      ...(currentPassword ? { body: { current_password: currentPassword } } : {}),
      headers: reauthHeaders,
    });

    if (current?.bff) {
      deleteBffSession(current.bff.id);
    } else if (current) {
      authDatabase().prepare("DELETE FROM auth_sessions WHERE id=?").run(current.id);
    }
    return clearSessionCookie(privateResponse({ deleted: true }));
  } catch (error) {
    return authFailure(error);
  }
}
