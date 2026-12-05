import { NextRequest } from "next/server";
import { authFailure, backendSessionFetch, privateResponse } from "@/lib/auth-server";
import type { PolicymakerAnalyticsSummary } from "@/types/phase5";

const ALLOWED_PERIODS = new Set(["all", "30d", "90d", "1y"]);

export async function GET(request: NextRequest) {
  try {
    const rawPeriod = request.nextUrl.searchParams.get("period")?.trim() ?? "all";
    const period = ALLOWED_PERIODS.has(rawPeriod) ? rawPeriod : "all";
    const { data } = await backendSessionFetch<PolicymakerAnalyticsSummary>(
      request,
      `analytics/summary?period=${encodeURIComponent(period)}`,
    );
    return privateResponse({ summary: data });
  } catch (error) {
    return authFailure(error);
  }
}
