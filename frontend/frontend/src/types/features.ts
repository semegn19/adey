import { z } from "zod";
const text = z.string().trim().min(1).max(2000);
const short = z.string().trim().min(1).max(120);
const id = z.string().min(1).max(80);
export const permissionSchema = z.enum([
  "storage",
  "location",
  "microphone",
  "speech",
  "sharing",
  "statistics",
]);
export const languageSchema = z.enum(["en", "am", "om", "ti", "so"]);
export const incidentSchema = z
  .object({
    id: id.optional(),
    date: z.string().regex(/^\d{4}-\d{2}-\d{2}$/),
    person: short,
    relationship: short,
    category: z.enum([
      "physical",
      "emotional",
      "sexual",
      "financial",
      "digital",
      "other",
    ]),
    place: z.string().max(160),
    notes: text,
    witnesses: z.string().max(300),
    impact: z.string().max(500),
    nextSteps: z.string().max(500),
  })
  .strict();
export const commandSchema = z.discriminatedUnion("type", [
  z.object({ type: z.literal("consent"), enabled: z.boolean() }).strict(),
  z.object({ type: z.literal("language"), value: languageSchema }).strict(),
  z
    .object({
      type: z.literal("permission"),
      key: permissionSchema,
      enabled: z.boolean(),
    })
    .strict(),
  z
    .object({
      type: z.literal("notification"),
      circle: z.number().int().min(0).max(5),
    })
    .strict(),
  z.object({ type: z.literal("professional"), enabled: z.boolean() }).strict(),
  z
    .object({
      type: z.literal("mood"),
      value: z.enum(["radiant", "good", "okay", "low", "heavy"]),
    })
    .strict(),
  z
    .object({
      type: z.literal("assessment"),
      answers: z.array(z.enum(["yes", "no", "skip"])).length(5),
    })
    .strict(),
  z
    .object({ type: z.literal("join"), circle: z.number().int().min(0).max(5) })
    .strict(),
  z
    .object({
      type: z.literal("post"),
      circle: z.number().int().min(0).max(5),
      title: short,
      body: text,
    })
    .strict(),
  z.object({ type: z.literal("reply"), postId: id, body: text }).strict(),
  z
    .object({
      type: z.literal("postAction"),
      postId: id,
      action: z.enum(["like", "save", "hide", "report"]),
    })
    .strict(),
  z.object({ type: z.literal("bookmark"), resource: id }).strict(),
  z
    .object({
      type: z.literal("thread"),
      person: short,
      professional: z.boolean(),
    })
    .strict(),
  z
    .object({
      type: z.literal("threadAction"),
      id,
      action: z.enum(["accept-demo", "block", "report", "delete"]),
    })
    .strict(),
  z.object({ type: z.literal("message"), id, body: text }).strict(),
  z.object({ type: z.literal("demoReply"), id }).strict(),
  z
    .object({
      type: z.literal("gathering"),
      title: short,
      date: z.string().datetime(),
      link: z
        .string()
        .url()
        .max(300)
        .refine((s) => {
          try {
            const u = new URL(s);
            return (
              u.protocol === "https:" &&
              u.hostname === "meet.google.com" &&
              !u.username &&
              !u.password
            );
          } catch {
            return false;
          }
        }),
    })
    .strict(),
  z.object({ type: z.literal("rsvp"), id }).strict(),
  z
    .object({ type: z.literal("verification"), confirmed: z.literal(true) })
    .strict(),
  z
    .object({
      type: z.literal("buddyPlan"),
      from: short,
      to: short,
      time: z.string().regex(/^\d{2}:\d{2}$/),
    })
    .strict(),
  z
    .object({
      type: z.literal("buddy"),
      action: z.enum([
        "request",
        "accept-demo",
        "accept-incoming",
        "decline-incoming",
        "start",
        "end",
        "reset",
        "block",
      ]),
    })
    .strict(),
  z.object({ type: z.literal("familyInvite"), name: short }).strict(),
  z
    .object({
      type: z.literal("family"),
      id,
      action: z.enum([
        "accept-demo",
        "request",
        "consent-demo",
        "stop",
        "remove",
      ]),
    })
    .strict(),
  z
    .object({
      type: z.literal("contact"),
      name: short,
      phone: z.string().regex(/^\+[1-9]\d{1,14}$/),
    })
    .strict(),
  z.object({ type: z.literal("removeContact"), id }).strict(),
  z
    .object({
      type: z.literal("guard"),
      mode: z.enum(["sos", "duress"]),
      method: z.enum(["button", "voice", "shake"]),
      phrase: z.string().trim().min(3).max(60),
      interval: z.number().int().min(15).max(120),
      nearby: z.boolean(),
    })
    .strict(),
  z
    .object({
      type: z.literal("emergency"),
      action: z.enum(["sos", "duress", "stop", "retry"]),
    })
    .strict(),
  z.object({ type: z.literal("incident"), entry: incidentSchema }).strict(),
  z.object({ type: z.literal("removeIncident"), id }).strict(),
  z.object({ type: z.literal("assistant"), message: text }).strict(),
  z.object({ type: z.literal("clearAssistant") }).strict(),
  z
    .object({
      type: z.literal("feedback"),
      kind: z.enum(["institution", "correction", "community"]),
      subject: short,
      body: text,
    })
    .strict(),
  z
    .object({
      type: z.literal("content"),
      title: short,
      body: text,
      url: z
        .string()
        .url()
        .max(500)
        .refine((s) => s.startsWith("https://")),
      format: z.enum(["article", "video"]),
    })
    .strict(),
  z
    .object({
      type: z.literal("contentReview"),
      id,
      action: z.enum(["approve-demo", "reject-demo"]),
    })
    .strict(),
  z
    .object({
      type: z.literal("moderate"),
      id,
      action: z.enum(["hide-demo", "dismiss-demo"]),
    })
    .strict(),
  z
    .object({
      type: z.literal("sms"),
      choice: z.enum(["menu", "support", "resources", "exit"]),
    })
    .strict(),
  z.object({ type: z.literal("stopSharing") }).strict(),
  z.object({ type: z.literal("clearData") }).strict(),
]);
export type FeatureCommand = z.infer<typeof commandSchema>;
export const commandEnvelopeSchema = z
  .object({
    command: commandSchema,
    version: z.number().int().nonnegative(),
    requestId: z.string().uuid(),
    synthetic: z.literal(true),
  })
  .strict();
const messageSchema = z.object({
  id: z.string(),
  body: z.string(),
  sender: z.enum(["you", "demo"]),
  at: z.number(),
});
const postSchema = z.object({
  id: z.string(),
  circle: z.number(),
  author: z.string(),
  title: z.string(),
  body: z.string(),
  liked: z.boolean(),
  saved: z.boolean(),
  hidden: z.boolean(),
  replies: z.array(messageSchema),
});
export const featureStateSchema = z.object({
  demo: z.literal(true),
  version: z.number(),
  expiresAt: z.number(),
  consent: z.boolean(),
  language: languageSchema,
  permissions: z.record(permissionSchema, z.boolean()),
  mood: z.string().nullable(),
  assessment: z.array(z.string()),
  joined: z.array(z.number()),
  notifications: z.array(z.number()),
  professional: z.boolean(),
  bookmarks: z.array(z.string()),
  posts: z.array(postSchema),
  threads: z.array(
    z.object({
      id: z.string(),
      person: z.string(),
      professional: z.boolean(),
      status: z.enum(["requested", "accepted", "blocked"]),
      messages: z.array(messageSchema),
    }),
  ),
  gatherings: z.array(
    z.object({
      id: z.string(),
      title: z.string(),
      date: z.string(),
      link: z.string(),
      joined: z.boolean(),
    }),
  ),
  verified: z.boolean(),
  buddy: z.object({
    phase: z.enum([
      "idle",
      "matched",
      "requested",
      "accepted",
      "active",
      "ended",
      "blocked",
    ]),
    from: z.string(),
    to: z.string(),
    time: z.string(),
    until: z.number(),
    incoming: z.boolean(),
  }),
  family: z.array(
    z.object({
      id: z.string(),
      name: z.string(),
      status: z.enum([
        "invited",
        "accepted",
        "requested",
        "sharing",
        "stopped",
      ]),
      until: z.number(),
    }),
  ),
  contacts: z.array(
    z.object({ id: z.string(), name: z.string(), phone: z.string() }),
  ),
  guards: z.object({
    sos: z.object({
      method: z.enum(["button", "voice", "shake"]),
      phrase: z.string(),
      interval: z.number(),
      nearby: z.boolean(),
    }),
    duress: z.object({
      method: z.enum(["button", "voice", "shake"]),
      phrase: z.string(),
      interval: z.number(),
      nearby: z.boolean(),
    }),
  }),
  emergency: z.object({
    mode: z.enum(["idle", "sos", "duress"]),
    events: z.array(z.object({ at: z.number(), text: z.string() })),
  }),
  incidents: z.array(incidentSchema.extend({ id: z.string() })),
  assistant: z.array(messageSchema),
  feedback: z.array(
    z.object({
      id: z.string(),
      kind: z.string(),
      subject: z.string(),
      body: z.string(),
      status: z.string(),
    }),
  ),
  content: z.array(
    z.object({
      id: z.string(),
      title: z.string(),
      body: z.string(),
      url: z.string(),
      format: z.string(),
      status: z.enum(["pending", "published", "rejected"]),
    }),
  ),
  sms: z.array(z.object({ choice: z.string(), reply: z.string() })),
});
export type FeatureState = z.infer<typeof featureStateSchema>;
export type Incident = z.infer<typeof incidentSchema>;
export type Language = z.infer<typeof languageSchema>;
