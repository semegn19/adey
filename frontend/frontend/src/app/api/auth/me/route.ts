import { NextRequest } from "next/server";
import { authenticatedSession, authFailure, clearSessionCookie, privateResponse } from "../../../../lib/auth-server";

export async function GET(request: NextRequest) {
  try {
    const current = await authenticatedSession(request);
    const response = privateResponse(current?.session ?? null);
    return current ? response : clearSessionCookie(response);
  } catch (error) { return authFailure(error); }
}
