import { NextRequest } from "next/server";
import { z } from "zod";
import {
  assertSameOrigin,
  authenticatedSession,
  AuthError,
  authFailure,
  backendSessionFetch,
  privateResponse,
  readJsonBody,
  resolveRequestLang,
} from "@/lib/auth-server";
import { backendFetch } from "@/lib/backend-client";
import type { ConsentPurposeItem } from "@/types/phase2";

interface BackendCatalogueItem {
  purpose: string;
  title: string;
  description: string;
  policy_version: string;
  retention_on_withdrawal: string;
}

interface BackendConsentStatus {
  purpose: string;
  title: string;
  description: string;
  policy_version: string;
  granted: boolean;
  granted_at: string | null;
  withdrawn_at: string | null;
}

interface BackendWithdrawResponse {
  purpose: string;
  granted: false;
  withdrawn_at: string;
  retention_explanation: string;
}

const consentMutationSchema = z
  .object({
    purpose: z.string().trim().min(2).max(64).regex(/^[a-z0-9_]+$/u),
    enabled: z.boolean(),
    policyVersion: z.string().trim().min(2).max(32).optional(),
  })
  .strict();

export async function GET(request: NextRequest) {
  try {
    const current = await authenticatedSession(request);
    const language = resolveRequestLang(request, current?.bff?.preferred_lang);
    const catalogue = await backendFetch<BackendCatalogueItem[]>(
      `consents/catalogue?lang=${encodeURIComponent(language)}`,
    );
    let statuses: BackendConsentStatus[] = [];
    if (current?.bff) {
      try {
        const res = await backendSessionFetch<BackendConsentStatus[]>(
          request,
          `consents?lang=${encodeURIComponent(language)}`,
        );
        statuses = res.data;
      } catch {
        statuses = [];
      }
    }
    const statusMap = new Map(statuses.map((s) => [s.purpose, s]));
    const items: ConsentPurposeItem[] = catalogue.map((spec) => {
      const state = statusMap.get(spec.purpose);
      return {
        purpose: spec.purpose,
        title: spec.title,
        description: spec.description,
        policy_version: state?.policy_version ?? spec.policy_version,
        retention_on_withdrawal: spec.retention_on_withdrawal,
        granted: state?.granted ?? false,
        granted_at: state?.granted_at ?? null,
        withdrawn_at: state?.withdrawn_at ?? null,
      };
    });
    return privateResponse({ items });
  } catch (error) {
    return authFailure(error);
  }
}

export async function POST(request: NextRequest) {
  try {
    assertSameOrigin(request);
    const parsed = consentMutationSchema.safeParse(await readJsonBody(request, 2048));
    if (!parsed.success) throw new AuthError("invalid_request", 400);

    const current = await authenticatedSession(request);
    const language = resolveRequestLang(request, current?.bff?.preferred_lang);
    const { purpose, enabled, policyVersion } = parsed.data;
    if (enabled) {
      let version = policyVersion;
      if (!version) {
        const catalogue = await backendFetch<BackendCatalogueItem[]>(
          `consents/catalogue?lang=${encodeURIComponent(language)}`,
        );
        version = catalogue.find((c) => c.purpose === purpose)?.policy_version;
      }
      if (!version) throw new AuthError("not_found", 404);
      const { data } = await backendSessionFetch<BackendConsentStatus>(
        request,
        `consents?lang=${encodeURIComponent(language)}`,
        {
          method: "POST",
          body: { purpose, policy_version: version },
        },
      );
      return privateResponse({ item: data, retentionExplanation: null as string | null });
    }

    const { data } = await backendSessionFetch<BackendWithdrawResponse>(
      request,
      `consents/${encodeURIComponent(purpose)}/withdraw?lang=${encodeURIComponent(language)}`,
      { method: "POST" },
    );
    return privateResponse({
      item: {
        purpose: data.purpose,
        granted: false,
        withdrawn_at: data.withdrawn_at,
      },
      retentionExplanation: data.retention_explanation,
    });
  } catch (error) {
    return authFailure(error);
  }
}
