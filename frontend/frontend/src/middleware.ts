import { previewEnabled } from "./lib/preview";
import { NextRequest, NextResponse } from "next/server";
import {
  authenticatedSession,
  authFailure,
  clearSessionCookie,
  noStore,
} from "./lib/auth-server";
import { isGuestAllowedPath } from "./lib/access-policy";

/** Kept as middleware.ts as requested; Next.js 16 also supports proxy.ts. */
export async function middleware(request: NextRequest) {
  try {
    const pathname = request.nextUrl.pathname;
    if (
      pathname.startsWith("/dashboard") &&
      request.cookies.get("adey_cover")?.value === "1"
    ) {
      return noStore(NextResponse.redirect(new URL("/calendar", request.url)));
    }

    const found = await authenticatedSession(request);
    const current =
      found?.session.user.email?.endsWith("@preview.invalid") && !previewEnabled()
        ? null
        : found;
    const dashboard = pathname === "/dashboard" || pathname.startsWith("/dashboard/");
    const guestAllowed = isGuestAllowedPath(pathname);

    if (dashboard) {
      if (!current && previewEnabled() && !guestAllowed) {
        const target = new URL("/preview", request.url);
        target.searchParams.set("next", pathname);
        return noStore(NextResponse.redirect(target));
      }
      if (!current && !guestAllowed) {
        const target = new URL("/signin", request.url);
        target.searchParams.set("next", pathname);
        return clearSessionCookie(noStore(NextResponse.redirect(target)));
      }
      if (current?.session.user.isGuest && !guestAllowed) {
        const target = new URL("/signin", request.url);
        target.searchParams.set("next", pathname);
        return noStore(NextResponse.redirect(target));
      }
    }

    if (current && !current.session.user.isGuest && !dashboard) {
      const dest =
        request.cookies.get("adey_cover")?.value === "1"
          ? "/calendar"
          : "/dashboard";
      return noStore(NextResponse.redirect(new URL(dest, request.url)));
    }

    const requestHeaders = new Headers(request.headers);
    requestHeaders.set("x-adey-pathname", pathname);
    const response = noStore(NextResponse.next({ request: { headers: requestHeaders } }));
    return current ? response : clearSessionCookie(response);
  } catch (error) {
    return authFailure(error);
  }
}

export const config = {
  runtime: "nodejs",
  matcher: ["/dashboard/:path*", "/signin", "/signup"],
};
