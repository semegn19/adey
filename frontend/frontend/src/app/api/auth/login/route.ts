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

export async function POST(request: NextRequest) {
  try {
    assertSameOrigin(request);
    const input = await readCredentials(request, false);
    const ipHeaders = forwardIpHeaders(request);
    const clientIp = clientRateLimitIp(request);
    const identifier = input.method === "email" ? input.email : input.phoneNumber;
    if (
      !(await consumeAuthLimit(`bff:login:ip:${clientIp}`, 20, 60_000)) ||
      !(await consumeAuthLimit(`bff:login:id:${identifier.toLowerCase()}`, 10, 60_000))
    ) {
      throw new AuthError("try_later", 429);
    }

    let tokens: BackendTokenPairResponse;
    try {
      tokens = await backendFetch<BackendTokenPairResponse>("auth/login", {
        method: "POST",
        body: { identifier, password: input.password },
        headers: ipHeaders,
      });
    } catch (error) {
      if (error instanceof BackendError && error.status === 401) {
        throw new AuthError("invalid_credentials", 401);
      }
      throw error;
    }

    const account = await backendFetch<BackendPrivateAccountResponse>("me/account", {
      token: tokens.access_token,
      headers: ipHeaders,
    });
    const response = await createUserBffSessionResponse(tokens, account, request, {
      status: 200,
    });
    response.cookies.set("adey_cover", "1", {
      path: "/",
      sameSite: "lax",
      secure: process.env.NODE_ENV === "production",
      maxAge: 604_800,
    });
    return response;
  } catch (error) {
    return authFailure(error);
  }
}
