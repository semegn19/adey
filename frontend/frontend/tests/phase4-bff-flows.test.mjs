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
  let body = options.rawBody;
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
  if (options.binary) {
    return {
      response,
      bytes: new Uint8Array(await response.arrayBuffer()),
      cookie: response.headers.get("set-cookie")?.split(";")[0],
    };
  }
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

test("Phase 4 BFF: trusted contacts, SOS/duress + audio, structured diary + export, live location sharing, and walking buddy", async () => {
  const emailA = `p4a-${randomUUID()}@example.org`;
  const emailB = `p4b-${randomUUID()}@example.org`;
  const password = "Strong BFF Passphrase 2026!";

  const regA = await call("/api/auth/register", {
    method: "POST",
    body: { method: "email", email: emailA, password, displayName: "SafetyA" },
  });
  assert.equal(regA.response.status, 201);
  const cookieA = regA.cookie;

  const regB = await call("/api/auth/register", {
    method: "POST",
    body: { method: "email", email: emailB, password, displayName: "SafetyB" },
  });
  assert.equal(regB.response.status, 201);
  const cookieB = regB.cookie;
  const profileB = regB.data.user.publicProfileId;

  // 1. Trusted Contacts: consent gated -> SMS invite + confirm -> In-App invite + confirm -> revoke
  const deniedContact = await call("/api/contacts", {
    method: "POST",
    cookie: cookieA,
    body: {
      action: "create",
      displayName: "Sister Selam",
      contactChannel: "sms",
      phone: "+251911223344",
    },
  });
  assert.equal(deniedContact.response.status, 403);
  assert.equal(deniedContact.data.error, "consent_required");

  assert.equal(
    (
      await call("/api/consents", {
        method: "POST",
        cookie: cookieA,
        body: { purpose: "trusted_contact_sharing", enabled: true },
      })
    ).response.status,
    200,
  );

  const smsInvite = await call("/api/contacts", {
    method: "POST",
    cookie: cookieA,
    body: {
      action: "create",
      displayName: "Sister Selam",
      relationshipLabel: "Sister",
      contactChannel: "sms",
      phone: "+251911223344",
    },
  });
  assert.equal(smsInvite.response.status, 201);
  assert.ok(smsInvite.data.contact.simulated_confirmation_code);

  const smsConfirm = await call("/api/contacts", {
    method: "POST",
    cookie: cookieA,
    body: {
      action: "confirm",
      contactId: smsInvite.data.contact.id,
      confirmationCode: smsInvite.data.contact.simulated_confirmation_code,
    },
  });
  assert.equal(smsConfirm.response.status, 200);
  assert.equal(smsConfirm.data.contact.status, "confirmed");

  const inAppInvite = await call("/api/contacts", {
    method: "POST",
    cookie: cookieA,
    body: {
      action: "create",
      displayName: "Buddy B",
      contactChannel: "in_app",
      targetProfileId: profileB,
    },
  });
  assert.equal(inAppInvite.response.status, 201);
  const contactBId = inAppInvite.data.contact.id;

  const inAppConfirm = await call("/api/contacts", {
    method: "POST",
    cookie: cookieB,
    body: { action: "confirm", contactId: contactBId },
  });
  assert.equal(inAppConfirm.response.status, 200);
  assert.equal(inAppConfirm.data.contact.status, "confirmed");

  // 2. Safety & Duress PIN + audio upload/delete (requires currentPassword)
  const badPinRes = await call("/api/safety", {
    method: "PUT",
    cookie: cookieA,
    body: { duressPin: "4829", currentPassword: "WrongPassword!" },
  });
  assert.equal(badPinRes.response.status, 401);

  const pinRes = await call("/api/safety", {
    method: "PUT",
    cookie: cookieA,
    body: { duressPin: "4829", currentPassword: password },
  });
  assert.equal(pinRes.response.status, 200);
  assert.equal(pinRes.data.updated, true);

  const sosRes = await call("/api/safety", {
    method: "POST",
    cookie: cookieA,
    body: { action: "sos", triggerMethod: "button", note: "Phase 4 SOS check" },
  });
  assert.equal(sosRes.response.status, 201);
  const sosId = sosRes.data.event.id;
  assert.ok(sosRes.data.event.honest_status_notice);
  assert.ok(sosRes.data.event.deliveries.some((d) => d.is_simulated === true));

  const repeatRes = await call("/api/safety", {
    method: "POST",
    cookie: cookieA,
    body: { action: "repeat", eventId: sosId },
  });
  assert.equal(repeatRes.response.status, 200);

  const audioForm = new FormData();
  audioForm.append(
    "file",
    new Blob([new Uint8Array([0x1a, 0x45, 0xdf, 0xa3, 0x9f, 0x42, 0x86, 0x81])], {
      type: "audio/webm",
    }),
    "safety.webm",
  );
  const audioBlocked = await call(`/api/safety/${sosId}/audio`, {
    method: "POST",
    cookie: cookieA,
    rawBody: audioForm,
  });
  assert.equal(audioBlocked.response.status, 403);

  assert.equal(
    (
      await call("/api/consents", {
        method: "POST",
        cookie: cookieA,
        body: { purpose: "sos_audio_recording", enabled: true },
      })
    ).response.status,
    200,
  );
  const audioForm2 = new FormData();
  audioForm2.append("file", new Blob(["WEBM_TEST_CLIP"], { type: "audio/webm" }), "safety.webm");
  const audioUploaded = await call(`/api/safety/${sosId}/audio`, {
    method: "POST",
    cookie: cookieA,
    rawBody: audioForm2,
  });
  assert.equal(audioUploaded.response.status, 200);
  assert.equal(audioUploaded.data.event.has_audio, true);

  const audioDeleted = await call(`/api/safety/${sosId}/audio`, {
    method: "DELETE",
    cookie: cookieA,
  });
  assert.equal(audioDeleted.response.status, 200);

  const cancelRes = await call("/api/safety", {
    method: "POST",
    cookie: cookieA,
    body: { action: "cancel", eventId: sosId, duressPin: "4829" },
  });
  assert.equal(cancelRes.response.status, 200);

  // 3. Structured Incident Diary CRUD + Export + Audio
  const diaryCreate = await call("/api/diary", {
    method: "POST",
    cookie: cookieA,
    body: {
      title: "Street incident log",
      narrative: "Followed near Bole road at dusk.",
      category: "stalking",
      person: "Unknown individual",
      relationship: "Stranger",
      location_text: "Bole Road",
      witnesses: "Shopkeeper",
      impact: "Felt unsafe",
      next_steps: "Take shared taxi",
      tags: ["commute"],
    },
  });
  assert.equal(diaryCreate.response.status, 201);
  const entryId = diaryCreate.data.entry.id;
  assert.equal(diaryCreate.data.entry.category, "stalking");
  assert.equal(diaryCreate.data.entry.person, "Unknown individual");

  const diaryPatch = await call("/api/diary", {
    method: "PATCH",
    cookie: cookieA,
    body: {
      id: entryId,
      title: "Updated street incident log",
      narrative: "Followed near Bole road and reported to trusted friend.",
      category: "stalking",
    },
  });
  assert.equal(diaryPatch.response.status, 200);

  const deniedDiaryExport = await call("/api/diary?export=1", { cookie: cookieA });
  assert.equal(deniedDiaryExport.response.status, 401);

  const diaryStepUp = await call("/api/auth/step-up", {
    method: "POST",
    cookie: cookieA,
    body: { currentPassword: password },
  });
  assert.equal(diaryStepUp.response.status, 200);

  const diaryExport = await call("/api/diary?export=1", {
    cookie: cookieA,
    headers: { "X-Step-Up-Token": diaryStepUp.data.stepUpToken },
  });
  assert.equal(diaryExport.response.status, 200);
  assert.ok(diaryExport.data.exportData.entry_count >= 1);

  assert.equal(
    (
      await call("/api/consents", {
        method: "POST",
        cookie: cookieA,
        body: { purpose: "incident_diary_audio", enabled: true },
      })
    ).response.status,
    200,
  );
  const dForm = new FormData();
  dForm.append(
    "file",
    new Blob([new Uint8Array([0x1a, 0x45, 0xdf, 0xa3, 0x9f, 0x42, 0x86, 0x81])], {
      type: "audio/webm",
    }),
    "diary.webm",
  );
  const dAudioUp = await call(`/api/diary/${entryId}/audio`, {
    method: "POST",
    cookie: cookieA,
    rawBody: dForm,
  });
  assert.equal(dAudioUp.response.status, 200);
  assert.equal(dAudioUp.data.entry.has_audio, true);

  const dAudioDown = await call(`/api/diary/${entryId}/audio`, {
    cookie: cookieA,
    binary: true,
  });
  assert.equal(dAudioDown.response.status, 200);
  assert.ok(dAudioDown.bytes.length > 0);

  assert.equal(
    (await call(`/api/diary?id=${entryId}`, { method: "DELETE", cookie: cookieA })).response.status,
    200,
  );

  // 4. Live Location Sharing (User A -> User B incoming -> stopAll)
  assert.equal(
    (
      await call("/api/consents", {
        method: "POST",
        cookie: cookieA,
        body: { purpose: "live_location_sharing", enabled: true },
      })
    ).response.status,
    200,
  );
  const locStart = await call("/api/location", {
    method: "POST",
    cookie: cookieA,
    body: {
      action: "start",
      purpose: "trusted_contact",
      durationMinutes: 15,
      recipientContactIds: [contactBId],
    },
  });
  assert.equal(locStart.response.status, 201);
  const sessionId = locStart.data.share.id;

  const locPing = await call("/api/location", {
    method: "POST",
    cookie: cookieA,
    body: { action: "ping", sessionId, lat: 9.03, lng: 38.74 },
  });
  assert.equal(locPing.response.status, 200);

  const locB = await call("/api/location", { cookie: cookieB });
  assert.equal(locB.response.status, 200);
  assert.ok(
    locB.data.incoming.some((s) => s.id === sessionId && s.last_lat === 9.03),
    "User B should see active incoming share from User A",
  );

  const stopAll = await call("/api/location", {
    method: "POST",
    cookie: cookieA,
    body: { action: "stopAll" },
  });
  assert.equal(stopAll.response.status, 200);
  assert.ok(stopAll.data.stopped >= 1);

  // 5. Walking Buddy: unverified User A is blocked, seeded Fayda-verified users can match & escalate
  const unverifiedBuddy = await call("/api/walking-buddy", { cookie: cookieA });
  assert.equal(unverifiedBuddy.response.status, 403);

  const loginB1 = await call("/api/auth/login", {
    method: "POST",
    body: { method: "phone", phoneNumber: "+251911000101", password: "BuddyDemo!2026" },
  });
  assert.equal(loginB1.response.status, 200);
  const cB1 = loginB1.cookie;

  const loginB2 = await call("/api/auth/login", {
    method: "POST",
    body: { method: "phone", phoneNumber: "+251911000102", password: "BuddyDemo!2026" },
  });
  assert.equal(loginB2.response.status, 200);
  const cB2 = loginB2.cookie;

  async function ensureBuddyEligible(cookie) {
    await call("/api/auth/safety-pledge", { method: "POST", cookie, body: {} });
    const existing = await call("/api/contacts", { cookie });
    if (!existing.data?.contacts?.some((c) => c.status === "confirmed")) {
      await call("/api/consents", {
        method: "POST",
        cookie,
        body: { purpose: "trusted_contact_sharing", enabled: true },
      });
      const inv = await call("/api/contacts", {
        method: "POST",
        cookie,
        body: {
          action: "create",
          displayName: "Emergency Family",
          contactChannel: "sms",
          phone: "+251911555666",
        },
      });
      if (inv.response.status === 201 && inv.data?.contact?.simulated_confirmation_code) {
        await call("/api/contacts", {
          method: "POST",
          cookie,
          body: {
            action: "confirm",
            contactId: inv.data.contact.id,
            confirmationCode: inv.data.contact.simulated_confirmation_code,
          },
        });
      }
    }
  }
  await ensureBuddyEligible(cB1);
  await ensureBuddyEligible(cB2);

  const startWin = new Date(Date.now() + 10 * 60_000).toISOString();
  const endWin = new Date(Date.now() + 70 * 60_000).toISOString();

  const req1 = await call("/api/walking-buddy", {
    method: "POST",
    cookie: cB1,
    body: {
      action: "createRequest",
      originArea: "Meskel Square",
      destinationArea: "Bole Medhanialem",
      departureWindowStart: startWin,
      departureWindowEnd: endWin,
    },
  });
  assert.equal(req1.response.status, 201);

  const req2 = await call("/api/walking-buddy", {
    method: "POST",
    cookie: cB2,
    body: {
      action: "createRequest",
      originArea: "Meskel Square",
      destinationArea: "Bole Medhanialem",
      departureWindowStart: startWin,
      departureWindowEnd: endWin,
    },
  });
  assert.equal(req2.response.status, 201);

  const candidates = await call(`/api/walking-buddy?requestId=${req1.data.request.id}`, {
    cookie: cB1,
  });
  assert.equal(candidates.response.status, 200);
  assert.ok(candidates.data.candidates.some((c) => c.id === req2.data.request.id));

  const proposed = await call("/api/walking-buddy", {
    method: "POST",
    cookie: cB1,
    body: {
      action: "proposeMatch",
      myRequestId: req1.data.request.id,
      candidateRequestId: req2.data.request.id,
    },
  });
  assert.equal(proposed.response.status, 201);
  const matchId = proposed.data.match.id;

  assert.equal(
    (
      await call("/api/walking-buddy", {
        method: "POST",
        cookie: cB1,
        body: { action: "consent", matchId },
      })
    ).response.status,
    200,
  );
  const consentB2 = await call("/api/walking-buddy", {
    method: "POST",
    cookie: cB2,
    body: { action: "consent", matchId },
  });
  assert.equal(consentB2.response.status, 200);

  const checkIn = await call("/api/walking-buddy", {
    method: "POST",
    cookie: cB1,
    body: { action: "checkIn", matchId },
  });
  assert.equal(checkIn.response.status, 200);

  const escalated = await call("/api/walking-buddy", {
    method: "POST",
    cookie: cB1,
    body: { action: "escalate", matchId },
  });
  assert.equal(escalated.response.status, 200);
  assert.equal(escalated.data.event.event_type, "sos");

  // 6. Authenticated SSR routes return HTTP 200 without runtime errors
  for (const route of [
    "/dashboard/emergency",
    "/dashboard/duress",
    "/dashboard/incidents",
    "/dashboard/contacts",
    "/dashboard/sos-settings",
    "/dashboard/family",
    "/dashboard/support",
  ]) {
    const pageRes = await fetch(`${base}${route}`, {
      headers: { Cookie: cookieA },
      redirect: "manual",
    });
    assert.equal(pageRes.status, 200, `${route} should render 200 for signed-in user`);
  }
});
