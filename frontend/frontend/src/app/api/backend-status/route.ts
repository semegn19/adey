import { NextResponse } from "next/server";
import { getBackendApiUrl } from "@/lib/backend-client";

export const maxDuration = 15;

/** Short, uncached probes keep each Vercel invocation bounded during a cold start. */
export async function GET() {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 8_000);
  let ready = false;
  try {
    const response = await fetch(new URL("/health", getBackendApiUrl()), {
      cache: "no-store",
      redirect: "error",
      signal: controller.signal,
      headers: { Accept: "application/json" },
    });
    if (response.ok) {
      const body = await response.json();
      ready = body?.status === "ok" && body?.database === "connected";
    }
  } catch {
    // Startup, connectivity failures, and bad configuration all remain not ready.
  } finally {
    clearTimeout(timer);
  }
  return NextResponse.json({ ready }, {
    status: ready ? 200 : 503,
    headers: { "Cache-Control": "no-store, max-age=0", ...(ready ? {} : { "Retry-After": "2" }) },
  });
}
