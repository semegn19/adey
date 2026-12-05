import assert from "node:assert/strict";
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

test("Phase 2 BFF: preferences, consents, resources/bookmarks, self-care/mood, assessment, ask RAG & directory", async () => {
  // 1. Start guest session
  let res = await call("/api/auth/guest", { method: "POST", body: { preferred_lang: "en" } });
  assert.equal(res.response.status, 201);
  const cookie = res.cookie;
  assert.ok(cookie);

  // 2. Preferences update (language + camouflage)
  res = await call("/api/preferences", {
    method: "PATCH",
    cookie,
    body: { language: "am", camouflageEnabled: false },
  });
  assert.equal(res.response.status, 200);
  assert.equal(res.data.language, "am");
  assert.equal(res.data.camouflageEnabled, false);

  // 3. Consents catalogue & toggle + withdraw explanation
  res = await call("/api/consents", { cookie });
  assert.equal(res.response.status, 200);
  assert.ok(res.data.items.some((i) => i.purpose === "self_assessment_save"));

  res = await call("/api/consents", {
    method: "POST",
    cookie,
    body: { purpose: "location_discovery", enabled: true },
  });
  assert.equal(res.response.status, 200);
  assert.equal(res.data.item.granted, true);

  res = await call("/api/consents", {
    method: "POST",
    cookie,
    body: { purpose: "location_discovery", enabled: false },
  });
  assert.equal(res.response.status, 200);
  assert.equal(res.data.item.granted, false);
  assert.ok(typeof res.data.retentionExplanation === "string" && res.data.retentionExplanation.length > 0);

  // 4. Resources & bookmark toggle
  res = await call("/api/resources?lang=en", { cookie });
  assert.equal(res.response.status, 200);
  assert.ok(res.data.items.length >= 1, "expected seeded published resources");
  const firstId = res.data.items[0].id;

  res = await call(`/api/resources/${firstId}/bookmark`, { method: "POST", cookie });
  assert.equal(res.response.status, 200);
  assert.equal(res.data.bookmarked, true);

  res = await call("/api/resources?lang=en", { cookie });
  assert.equal(res.response.status, 200);
  assert.ok(res.data.bookmarkedIds.includes(firstId));

  res = await call(`/api/resources/${firstId}/bookmark`, { method: "POST", cookie });
  assert.equal(res.response.status, 200);
  assert.equal(res.data.bookmarked, false);

  // 5. Self-care feed & mood check-in
  res = await call("/api/self-care?lang=en", { cookie });
  assert.equal(res.response.status, 200);
  assert.ok(res.data.feed.length >= 1, "expected seeded self-care feed");

  res = await call("/api/self-care", {
    method: "POST",
    cookie,
    body: { mood: "okay" },
  });
  assert.equal(res.response.status, 201);
  assert.equal(res.data.checkin.mood, "okay");

  res = await call("/api/self-care?lang=en", { cookie });
  assert.equal(res.response.status, 200);
  assert.equal(res.data.latestMood.mood, "okay");

  // 6. Self-assessment stateless vs consent-gated save & delete
  res = await call("/api/assessment?lang=en", { cookie });
  assert.equal(res.response.status, 200);
  assert.ok(res.data.template.questions.length >= 1);
  const answers = res.data.template.questions.map((q) => ({
    question_id: q.id,
    frequency: "sometimes",
  }));

  res = await call("/api/assessment?lang=en", {
    method: "POST",
    cookie,
    body: { answers, save: false },
  });
  assert.equal(res.response.status, 200);
  assert.equal(res.data.saved, false);
  assert.ok(res.data.reflection_band.length > 0);

  // Save without consent -> 403 consent_required
  res = await call("/api/assessment?lang=en", {
    method: "POST",
    cookie,
    body: { answers, save: true },
  });
  assert.equal(res.response.status, 403);
  assert.equal(res.data.error, "consent_required");

  // Grant consent then save & delete
  res = await call("/api/consents", {
    method: "POST",
    cookie,
    body: { purpose: "self_assessment_save", enabled: true },
  });
  assert.equal(res.response.status, 200);

  res = await call("/api/assessment?lang=en", {
    method: "POST",
    cookie,
    body: { answers, save: true },
  });
  assert.equal(res.response.status, 200);
  assert.equal(res.data.saved, true);
  assert.ok(res.data.saved_record_id);

  res = await call(`/api/assessment?id=${res.data.saved_record_id}`, {
    method: "DELETE",
    cookie,
  });
  assert.equal(res.response.status, 200);
  assert.equal(res.data.deleted, true);

  // 7. Ask Adey RAG chat & conversation delete
  res = await call("/api/ask", {
    method: "POST",
    cookie,
    body: { message: "Selam", lang: "en", save_history: true },
  });
  assert.equal(res.response.status, 200);
  assert.ok(typeof res.data.reply === "string" && res.data.reply.length > 0);
  assert.ok(typeof res.data.disclaimer === "string" && res.data.disclaimer.length > 0);

  if (res.data.conversation_id) {
    const listRes = await call("/api/ask", { cookie });
    assert.equal(listRes.response.status, 200);
    assert.ok(listRes.data.conversations.some((c) => c.id === res.data.conversation_id));

    const delRes = await call(`/api/ask?conversationId=${res.data.conversation_id}`, {
      method: "DELETE",
      cookie,
    });
    assert.equal(delRes.response.status, 200);
    assert.equal(delRes.data.deleted, true);
  }

  // 8. Directory listings + verified assistance request
  res = await call("/api/directory?accepts_referrals=true&lang=en", { cookie });
  assert.equal(res.response.status, 200);
  const orgListing = res.data.listings.find((l) => l.organization_id);
  assert.ok(orgListing, "expected at least one verified listing linked to an organization");

  // Guest cannot request in_app contact
  res = await call("/api/directory", {
    method: "POST",
    cookie,
    body: {
      organizationId: orgListing.organization_id,
      serviceListingId: orgListing.id,
      preferredContactMethod: "in_app",
    },
  });
  assert.ok(res.response.status >= 400 && res.response.status < 500);

  // Guest succeeds with phone callback
  res = await call("/api/directory", {
    method: "POST",
    cookie,
    body: {
      organizationId: orgListing.organization_id,
      serviceListingId: orgListing.id,
      preferredContactMethod: "phone",
      contactInfo: "+251911000222",
      note: "Need confidential clinic referral information",
    },
  });
  assert.equal(res.response.status, 201);
  assert.equal(res.data.status, "submitted");
});
