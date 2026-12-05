import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";
import { test } from "node:test";

const base = (process.env.ADEY_AUTH_TEST_URL || "http://127.0.0.1:3005").replace(/\/+$/u, "");

async function call(path, options = {}) {
  const headers = new Headers(options.headers || {});
  if (options.cookie) headers.set("Cookie", options.cookie);
  if (options.method && options.method !== "GET" && options.method !== "HEAD") {
    headers.set("Origin", options.origin ?? base);
  }
  let body;
  if (options.body !== undefined) {
    headers.set("Content-Type", "application/json");
    body = JSON.stringify(options.body);
  }
  const response = await fetch(`${base}${path}`, {
    method: options.method ?? "GET",
    headers,
    body,
    redirect: "manual",
  });
  const text = await response.text();
  let data;
  try {
    data = text ? JSON.parse(text) : undefined;
  } catch {
    data = text;
  }
  return {
    response,
    data,
    cookie: response.headers.get("set-cookie")?.split(";")[0],
  };
}

test("Phase 3 BFF: 6 circles, join/notifications, posts/replies/likes/reports, private DMs & blocking, gatherings", async () => {
  // 1. Register user A and user B via BFF
  const emailA = `c3a-${randomUUID()}@example.org`;
  const emailB = `c3b-${randomUUID()}@example.org`;
  const password = "Strong BFF Passphrase 2026!";

  const regA = await call("/api/auth/register", {
    method: "POST",
    body: { method: "email", email: emailA, password, displayName: "CircleA" },
  });
  assert.equal(regA.response.status, 201);
  const cookieA = regA.cookie;
  const profileA = regA.data.user.publicProfileId;
  assert.ok(cookieA && profileA);

  const regB = await call("/api/auth/register", {
    method: "POST",
    body: { method: "email", email: emailB, password, displayName: "CircleB" },
  });
  assert.equal(regB.response.status, 201);
  const cookieB = regB.cookie;
  const profileB = regB.data.user.publicProfileId;
  assert.ok(cookieB && profileB);

  // 2. Circles list (6 seeded circles) & guest readability
  const guest = await call("/api/auth/guest", { method: "POST", body: { preferred_lang: "en" } });
  assert.equal(guest.response.status, 201);
  const guestCookie = guest.cookie;

  const circlesGuest = await call("/api/circles?lang=en", { cookie: guestCookie });
  assert.equal(circlesGuest.response.status, 200);
  assert.ok(circlesGuest.data.circles.length >= 6, "expected 6 seeded topic Circles");
  const circleId = circlesGuest.data.circles[0].id;

  // Guest cannot join a Circle
  const guestJoin = await call("/api/circles", {
    method: "POST",
    cookie: guestCookie,
    body: { action: "join", circleId },
  });
  assert.equal(guestJoin.response.status, 403);

  // User A and B join Circle, toggle notifications
  assert.equal(
    (await call("/api/circles", { method: "POST", cookie: cookieA, body: { action: "join", circleId } }))
      .response.status,
    200,
  );
  assert.equal(
    (await call("/api/circles", { method: "POST", cookie: cookieB, body: { action: "join", circleId } }))
      .response.status,
    200,
  );
  const notifRes = await call("/api/circles", {
    method: "POST",
    cookie: cookieA,
    body: {
      action: "notifications",
      circleId,
      notificationsEnabled: false,
      digestMode: "muted",
    },
  });
  assert.equal(notifRes.response.status, 200);
  assert.equal(notifRes.data.membership.digest_mode, "muted");

  // 3. Create post as User A, read as Guest, reply/like/report as User B
  const postRes = await call(`/api/circles/${circleId}/posts`, {
    method: "POST",
    cookie: cookieA,
    body: { title: "Finding peace", body: "Deep breaths in the morning help me reset." },
  });
  assert.equal(postRes.response.status, 201);
  const postId = postRes.data.post.id;

  const guestPosts = await call(`/api/circles/${circleId}/posts`, { cookie: guestCookie });
  assert.equal(guestPosts.response.status, 200);
  assert.ok(guestPosts.data.posts.some((p) => p.id === postId));

  const replyRes = await call(`/api/posts/${postId}`, {
    method: "POST",
    cookie: cookieB,
    body: { action: "reply", body: "Thank you for sharing this!" },
  });
  assert.equal(replyRes.response.status, 201);
  const replyId = replyRes.data.comment.id;

  const likeRes = await call(`/api/posts/${postId}`, {
    method: "POST",
    cookie: cookieB,
    body: { action: "like" },
  });
  assert.equal(likeRes.response.status, 200);
  assert.equal(likeRes.data.liked, true);
  assert.equal(likeRes.data.like_count, 1);

  const reportRes = await call(`/api/posts/${postId}`, {
    method: "POST",
    cookie: cookieB,
    body: { action: "report", targetType: "post", targetId: postId, reason: "other", details: "Test review" },
  });
  assert.equal(reportRes.response.status, 201);

  // 4. Delete own comment & own post
  assert.equal(
    (await call(`/api/posts/${postId}?commentId=${replyId}`, { method: "DELETE", cookie: cookieB }))
      .response.status,
    200,
  );
  assert.equal(
    (await call(`/api/posts/${postId}`, { method: "DELETE", cookie: cookieA })).response.status,
    200,
  );

  // 5. Public profile, Private DM request -> accept -> send message -> delete -> block
  const profView = await call(`/api/profiles/${profileB}`, { cookie: cookieA });
  assert.equal(profView.response.status, 200);
  assert.ok(profView.data.profile.pseudonym_handle);

  const startConv = await call("/api/messages", {
    method: "POST",
    cookie: cookieA,
    body: { action: "start", targetProfileId: profileB },
  });
  assert.equal(startConv.response.status, 201);
  const convId = startConv.data.conversation.id;
  assert.equal(startConv.data.conversation.status, "pending_request");

  // User B accepts
  const acceptConv = await call("/api/messages", {
    method: "POST",
    cookie: cookieB,
    body: { action: "accept", conversationId: convId },
  });
  assert.equal(acceptConv.response.status, 200);
  assert.equal(acceptConv.data.conversation.status, "active");

  // User A sends message, reads it, deletes it
  const sendMsg = await call("/api/messages", {
    method: "POST",
    cookie: cookieA,
    body: { action: "send", conversationId: convId, body: "Hi sister, checking in." },
  });
  assert.equal(sendMsg.response.status, 201);
  const msgId = sendMsg.data.message.id;

  const listMsgs = await call(`/api/messages?conversationId=${convId}`, { cookie: cookieB });
  assert.equal(listMsgs.response.status, 200);
  assert.ok(listMsgs.data.messages.some((m) => m.id === msgId && m.body === "Hi sister, checking in."));

  assert.equal(
    (await call(`/api/messages?conversationId=${convId}&messageId=${msgId}`, { method: "DELETE", cookie: cookieA }))
      .response.status,
    200,
  );

  // User A leaves/archives conversation without blocking User B
  const leaveConv = await call("/api/messages", {
    method: "POST",
    cookie: cookieA,
    body: { action: "leave", conversationId: convId },
  });
  assert.equal(leaveConv.response.status, 200);
  assert.equal(leaveConv.data.left, true);
  const aInboxAfterLeave = await call("/api/messages", { cookie: cookieA });
  assert.equal(aInboxAfterLeave.data.conversations.some((c) => c.id === convId), false);
  const bInboxAfterLeave = await call("/api/messages", { cookie: cookieB });
  assert.equal(bInboxAfterLeave.data.conversations.some((c) => c.id === convId), true);

  // User B blocks User A
  const blockRes = await call(`/api/profiles/${profileA}`, {
    method: "POST",
    cookie: cookieB,
    body: { action: "block" },
  });
  assert.equal(blockRes.response.status, 200);
  assert.equal(blockRes.data.blocked, true);

  // Sending in blocked thread returns 403
  const blockedSend = await call("/api/messages", {
    method: "POST",
    cookie: cookieA,
    body: { action: "send", conversationId: convId, body: "Should fail" },
  });
  assert.equal(blockedSend.response.status, 403);

  // 6. Group gatherings list
  const gatheringsRes = await call("/api/gatherings?lang=en", { cookie: cookieA });
  assert.equal(gatheringsRes.response.status, 200);
  assert.ok(Array.isArray(gatheringsRes.data.sessions));
});
