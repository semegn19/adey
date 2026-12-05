import { NextRequest } from "next/server";
import { z } from "zod";
import {
  assertSameOrigin,
  AuthError,
  authFailure,
  backendSessionFetch,
  privateResponse,
  readJsonBody,
} from "@/lib/auth-server";
import type { TrustedContactItem } from "@/types/phase4";

const contactActionSchema = z.discriminatedUnion("action", [
  z
    .object({
      action: z.literal("create"),
      displayName: z.string().trim().min(1).max(100),
      relationshipLabel: z.string().trim().max(64).optional(),
      contactChannel: z.enum(["sms", "in_app"]).default("sms"),
      phone: z.string().trim().max(32).optional(),
      targetProfileId: z.string().uuid().optional(),
    })
    .strict(),
  z
    .object({
      action: z.literal("confirm"),
      contactId: z.string().uuid(),
      confirmationCode: z.string().trim().min(4).max(16).optional(),
    })
    .strict(),
  z
    .object({
      action: z.literal("revoke"),
      contactId: z.string().uuid(),
    })
    .strict(),
]);

export async function GET(request: NextRequest) {
  try {
    const { data } = await backendSessionFetch<TrustedContactItem[]>(
      request,
      "trusted-contacts",
    );
    return privateResponse({ contacts: data });
  } catch (error) {
    return authFailure(error);
  }
}

export async function POST(request: NextRequest) {
  try {
    assertSameOrigin(request);
    const parsed = contactActionSchema.safeParse(await readJsonBody(request, 4096));
    if (!parsed.success) throw new AuthError("invalid_request", 400);

    const cmd = parsed.data;
    if (cmd.action === "create") {
      const { data } = await backendSessionFetch<TrustedContactItem>(
        request,
        "trusted-contacts",
        {
          method: "POST",
          body: {
            display_name: cmd.displayName,
            ...(cmd.relationshipLabel ? { relationship_label: cmd.relationshipLabel } : {}),
            contact_channel: cmd.contactChannel,
            ...(cmd.contactChannel === "sms"
              ? { phone: cmd.phone }
              : { target_profile_id: cmd.targetProfileId }),
          },
        },
      );
      return privateResponse({ contact: data }, 201);
    }

    if (cmd.action === "confirm") {
      const { data } = await backendSessionFetch<TrustedContactItem>(
        request,
        `trusted-contacts/${cmd.contactId}/confirm`,
        {
          method: "POST",
          body: cmd.confirmationCode
            ? { confirmation_code: cmd.confirmationCode }
            : undefined,
        },
      );
      return privateResponse({ contact: data });
    }

    const { data } = await backendSessionFetch<TrustedContactItem>(
      request,
      `trusted-contacts/${cmd.contactId}/revoke`,
      { method: "POST" },
    );
    return privateResponse({ contact: data });
  } catch (error) {
    return authFailure(error);
  }
}
