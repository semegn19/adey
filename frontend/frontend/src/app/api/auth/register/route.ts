import { NextRequest } from "next/server";
import {
  assertSameOrigin,
  AuthError,
  authFailure,
  clientRateLimitIp,
  createUserBffSessionResponse,
  forwardIpHeaders,
  readCredentials,
} from "../../../../lib/auth-server";
import { consumeAuthLimit } from "../../../../lib/auth-store";
import {
  BackendError,
  backendFetch,
  type BackendPrivateAccountResponse,
  type BackendTokenPairResponse,
} from "../../../../lib/backend-client";

function toCandidateHandle(displayName?: string): string | undefined {
  if (!displayName) return undefined;
  const normalized = displayName
    .trim()
    .replace(/\s+/gu, "_")
    .replace(/[^a-zA-Z0-9_-]/gu, "");
  if (normalized.length >= 3 && normalized.length <= 32) {
    return normalized;
  }
  return undefined;
}

export async function POST(request: NextRequest) {
  try {
    assertSameOrigin(request);
    const input = await readCredentials(request, true);
    const ipHeaders = forwardIpHeaders(request);
    const clientIp = clientRateLimitIp(request);
    if (!(await consumeAuthLimit(`bff:register:ip:${clientIp}`, 20, 60_000))) {
      throw new AuthError("try_later", 429);
    }
    const preferredLang = request.cookies.get("adey_language")?.value;
    const validLang = ["en", "am", "om", "ti", "so"].includes(preferredLang ?? "")
      ? preferredLang
      : "en";
    const candidateHandle = toCandidateHandle(input.displayName);

    const basePayload = {
      ...(input.method === "email" ? { email: input.email } : { phone: input.phoneNumber }),
      password: input.password,
      preferred_lang: validLang,
    };

    let tokens: BackendTokenPairResponse;
    try {
      tokens = await backendFetch<BackendTokenPairResponse>("auth/register", {
        method: "POST",
        body: candidateHandle
          ? { ...basePayload, pseudonym_handle: candidateHandle }
          : basePayload,
        headers: ipHeaders,
      });
    } catch (error) {
      if (error instanceof BackendError && error.status === 409 && candidateHandle) {
        // Retry without handle in case displayName collided with an existing pseudonym;
        // duplicate email/phone will still return 409 below.
        try {
          tokens = await backendFetch<BackendTokenPairResponse>("auth/register", {
            method: "POST",
            body: basePayload,
            headers: ipHeaders,
          });
        } catch (retryErr) {
          if (retryErr instanceof BackendError && retryErr.status === 409) {
            throw new AuthError("registration_unavailable", 409);
          }
          throw retryErr;
        }
      } else if (error instanceof BackendError && error.status === 409) {
        throw new AuthError("registration_unavailable", 409);
      } else {
        throw error;
      }
    }

    const account = await backendFetch<BackendPrivateAccountResponse>("me/account", {
      token: tokens.access_token,
      headers: ipHeaders,
    });
    return await createUserBffSessionResponse(tokens, account, request, {
      status: 201,
      displayName: input.displayName || tokens.pseudonym_handle,
    });
  } catch (error) {
    return authFailure(error);
  }
}
