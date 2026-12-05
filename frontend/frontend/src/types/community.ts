import { z } from "zod";

const id = z.string().uuid();
const text = (max: number) => z.string().trim().min(1).max(max);
const circle = z.number().int().min(0).max(5);
export const communityCommandSchema = z.discriminatedUnion("type", [
  z.object({ type: z.literal("join"), circle, joined: z.boolean() }).strict(),
  z
    .object({
      type: z.literal("post"),
      circle,
      title: text(120),
      body: text(4000),
      consent: z.literal(true),
    })
    .strict(),
  z
    .object({
      type: z.literal("reply"),
      postId: id,
      body: text(2000),
      consent: z.literal(true),
    })
    .strict(),
  z
    .object({ type: z.literal("like"), postId: id, liked: z.boolean() })
    .strict(),
  z.object({ type: z.literal("deletePost"), postId: id }).strict(),
  z.object({ type: z.literal("deleteReply"), replyId: id }).strict(),
  z.object({ type: z.literal("deleteMessage"), messageId: id }).strict(),
  z.object({ type: z.literal("requestChat"), memberId: id }).strict(),
  z
    .object({
      type: z.literal("chatDecision"),
      threadId: id,
      accept: z.boolean(),
    })
    .strict(),
  z
    .object({
      type: z.literal("message"),
      threadId: id,
      body: text(4000),
      consent: z.literal(true),
    })
    .strict(),
  z.object({ type: z.literal("block"), memberId: id }).strict(),
  z
    .object({ type: z.literal("report"), memberId: id, reason: text(1000) })
    .strict(),
  z
    .object({
      type: z.literal("invite"),
      code: z
        .string()
        .trim()
        .regex(/^[a-f0-9]{16}$/i),
    })
    .strict(),
  z
    .object({
      type: z.literal("invitationDecision"),
      connectionId: id,
      accept: z.boolean(),
    })
    .strict(),
  z.object({ type: z.literal("removeConnection"), connectionId: id }).strict(),
  z
    .object({
      type: z.literal("startSharing"),
      connectionId: id,
      consent: z.literal(true),
    })
    .strict(),
  z.object({ type: z.literal("stopSharing") }).strict(),
  z
    .object({
      type: z.literal("position"),
      lat: z.number().min(-90).max(90),
      lng: z.number().min(-180).max(180),
      accuracy: z.number().min(0).max(100000),
      capturedAt: z.number().int().positive(),
    })
    .strict(),
]);
export const communityEnvelopeSchema = z
  .object({ requestId: id, command: communityCommandSchema })
  .strict();
export type CommunityCommand = z.infer<typeof communityCommandSchema>;

export const memberSchema = z.object({ id, name: z.string() });
const positionSchema = z.object({
  lat: z.number(),
  lng: z.number(),
  accuracy: z.number(),
  capturedAt: z.number(),
});
export type Position = z.infer<typeof positionSchema>;
const replySchema = z.object({
  id,
  author: memberSchema,
  body: z.string(),
  createdAt: z.number(),
});
const postSchema = z.object({
  id,
  circle,
  author: memberSchema,
  title: z.string(),
  body: z.string(),
  createdAt: z.number(),
  liked: z.boolean(),
  likes: z.number(),
  replyCount: z.number(),
  replies: z.array(replySchema),
});
const threadSchema = z.object({
  id,
  member: memberSchema,
  incoming: z.boolean(),
  status: z.enum(["pending", "accepted", "declined"]),
  updatedAt: z.number(),
});
const connectionSchema = z.object({
  id,
  member: memberSchema,
  incoming: z.boolean(),
  status: z.enum(["pending", "accepted"]),
  sharingUntil: z.number(),
  receivingUntil: z.number(),
  position: positionSchema.nullable(),
});
export const communitySnapshotSchema = z.object({
  me: memberSchema.extend({ code: z.string() }),
  joined: z.array(circle),
  posts: z.array(postSchema),
  nextPost: z.number().nullable(),
  threads: z.array(threadSchema),
  connections: z.array(connectionSchema),
  messages: z.array(
    z.object({ id, authorId: id, body: z.string(), createdAt: z.number() }),
  ),
  nextMessage: z.number().nullable(),
});
export type CommunitySnapshot = z.infer<typeof communitySnapshotSchema>;
export type CommunityQuery = {
  circle?: number;
  beforePost?: number;
  thread?: string;
  beforeMessage?: number;
};
export const placeSchema = z.object({
  id: z.string(),
  name: z.string(),
  kind: z.enum(["hospital", "clinic", "police", "support"]),
  lat: z.number(),
  lng: z.number(),
  address: z.string(),
  phone: z.string(),
  hours: z.string(),
  source: z.string().url(),
});
export const placesResponseSchema = z.object({
  places: z.array(placeSchema),
  fetchedAt: z.number(),
  source: z.literal("OpenStreetMap"),
});
export type Place = z.infer<typeof placeSchema>;
export const directionStepSchema = z.object({
  instruction: z.string(),
  road: z.string(),
  distanceMeters: z.number(),
  durationSeconds: z.number(),
});
export const directionsResponseSchema = z.object({
  mode: z.enum(["walking", "driving"]),
  distanceMeters: z.number(),
  durationSeconds: z.number(),
  geometry: z.array(z.tuple([z.number(), z.number()])),
  steps: z.array(directionStepSchema),
  fallback: z.boolean(),
});
export type DirectionStep = z.infer<typeof directionStepSchema>;
export type DirectionsResponse = z.infer<typeof directionsResponseSchema>;
