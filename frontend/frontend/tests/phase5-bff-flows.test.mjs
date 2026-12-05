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

test("Phase 5 BFF: verification + evidence, institutional reporting/reviews, moderation, insights, voice, account export & self-delete", async () => {
  const emailA = `p5a-${randomUUID()}@example.org`;
  const password = "Strong BFF Passphrase 2026!";

  const regA = await call("/api/auth/register", {
    method: "POST",
    body: { method: "email", email: emailA, password, displayName: "Phase5User" },
  });
  assert.equal(regA.response.status, 201);
  const cookieA = regA.cookie;

  // 1. Verification: Fayda demo toggle + professional application + evidence + verifier review
  const faydaRes = await call("/api/verification", {
    method: "POST",
    cookie: cookieA,
    body: { action: "faydaDemo", verified: true },
  });
  assert.equal(faydaRes.response.status, 200);
  assert.equal(faydaRes.data.fayda.is_fayda_verified_dummy, true);

  const applyPro = await call("/api/verification", {
    method: "POST",
    cookie: cookieA,
    body: {
      action: "applyProfessional",
      specialty: "legal",
      licenseNumberRef: "BAR-2026-99",
      bioPublic: "Legal counselor",
      verificationContactNotes: "Call Addis Legal Aid reception",
    },
  });
  assert.equal(applyPro.response.status, 201);
  const appId = applyPro.data.application.id;

  const evForm = new FormData();
  evForm.append("evidenceType", "license");
  evForm.append(
    "file",
    new Blob(["%PDF-1.4\n%Phase5 evidence fixture"], { type: "application/pdf" }),
    "license.pdf",
  );
  const evUp = await call(`/api/verification/${appId}/evidence`, {
    method: "POST",
    cookie: cookieA,
    rawBody: evForm,
  });
  assert.equal(evUp.response.status, 201);
  const evId = evUp.data.evidence.id;

  const verifierLogin = await call("/api/auth/login", {
    method: "POST",
    body: { method: "email", email: "verifier@bruhenat.local", password: "VerifierDemo!2026" },
  });
  assert.equal(verifierLogin.response.status, 200);
  const verifierCookie = verifierLogin.cookie;

  const queueRes = await call("/api/verification?queue=1", { cookie: verifierCookie });
  assert.equal(queueRes.response.status, 200);
  assert.ok(queueRes.data.applications.some((a) => a.id === appId));

  const evDown = await call(`/api/verification/${appId}/evidence?evidenceId=${evId}`, {
    cookie: verifierCookie,
    binary: true,
  });
  assert.equal(evDown.response.status, 200);
  assert.ok(evDown.bytes.length > 0);

  const approveRes = await call("/api/verification", {
    method: "POST",
    cookie: verifierCookie,
    body: {
      action: "review",
      applicationId: appId,
      decision: "approved",
      contactChecked: true,
      evidenceChecked: true,
      decisionNotes: "Verified credential",
    },
  });
  assert.equal(approveRes.response.status, 200);
  assert.equal(approveRes.data.application.status, "approved");

  // 2. Institutional reporting, tracking, and private service review
  const dirRes = await call("/api/directory?accepts_referrals=true", { cookie: cookieA });
  assert.equal(dirRes.response.status, 200);
  const referralListing = dirRes.data.listings.find((l) => l.organization_id);
  if (referralListing) {
    const reqCreate = await call("/api/directory", {
      method: "POST",
      cookie: cookieA,
      body: {
        organizationId: referralListing.organization_id,
        serviceListingId: referralListing.id,
        preferredContactMethod: "in_app",
        note: "Phase 5 institutional assistance check",
      },
    });
    assert.equal(reqCreate.response.status, 201);

    const myReqs = await call("/api/directory?myRequests=1", { cookie: cookieA });
    assert.equal(myReqs.response.status, 200);
    assert.ok(
      myReqs.data.requests.some((r) => r.organization_id === referralListing.organization_id),
    );

    const reviewRes = await call("/api/institutions", {
      method: "POST",
      cookie: cookieA,
      body: {
        action: "submitReview",
        orgId: referralListing.organization_id,
        serviceQualityScore: 5,
        accessibilityScore: 4,
        comment: "Helpful intake desk.",
        escalateToAdmin: false,
      },
    });
    assert.equal(reviewRes.response.status, 201);
  }

  // 3. Moderation access control + queue fetch
  const modDenied = await call("/api/moderation", { cookie: cookieA });
  assert.equal(modDenied.response.status, 403);

  const modLogin = await call("/api/auth/login", {
    method: "POST",
    body: { method: "email", email: "moderator@bruhenat.local", password: "ModeratorDemo!2026" },
  });
  assert.equal(modLogin.response.status, 200);
  const modList = await call("/api/moderation", { cookie: modLogin.cookie });
  assert.equal(modList.response.status, 200);
  assert.ok(Array.isArray(modList.data.cases));

  // 4. Policymaker Insights access control + suppressed summary
  const insightsDenied = await call("/api/insights", { cookie: cookieA });
  assert.equal(insightsDenied.response.status, 403);

  const policyLogin = await call("/api/auth/login", {
    method: "POST",
    body: { method: "email", email: "policymaker@bruhenat.local", password: "PolicyDemo!2026" },
  });
  assert.equal(policyLogin.response.status, 200);
  const insightsRes = await call("/api/insights", { cookie: policyLogin.cookie });
  assert.equal(insightsRes.response.status, 200);
  assert.ok(insightsRes.data.summary.suppression_threshold >= 5);

  // 5. Voice Intent Routing
  const voiceBlocked = await call("/api/voice", {
    method: "POST",
    cookie: cookieA,
    body: { transcript: "help me emergency", language: "en", micPermissionConfirmed: false },
  });
  assert.equal(voiceBlocked.response.status, 403);

  const voiceOk = await call("/api/voice", {
    method: "POST",
    cookie: cookieA,
    body: { transcript: "help me emergency", language: "en", micPermissionConfirmed: true },
  });
  assert.equal(voiceOk.response.status, 200);
  assert.equal(voiceOk.data.result.intent, "trigger_sos");

  // 6. Authenticated SSR HTTP 200 on all Phase 5 routes before deleting User A
  for (const routePath of [
    "/dashboard/space",
    "/dashboard/verification",
    "/dashboard/report",
    "/dashboard/consultation",
    "/dashboard/partner",
    "/dashboard/studio",
    "/dashboard/moderation",
    "/dashboard/insights",
    "/dashboard/voice",
    "/dashboard/sms",
  ]) {
    const pageRes = await fetch(`${base}${routePath}`, {
      headers: { Cookie: cookieA },
      redirect: "manual",
    });
    assert.equal(pageRes.status, 200, `${routePath} should return 200`);
  }

  // 7. Account pseudonym update, data export, and permanent self-deletion
  const newHandle = `p5_handle_${randomUUID().slice(0, 8)}`;
  const patchProf = await call("/api/account", {
    method: "PATCH",
    cookie: cookieA,
    body: { pseudonymHandle: newHandle },
  });
  assert.equal(patchProf.response.status, 200);
  assert.equal(patchProf.data.publicProfile.pseudonym_handle, newHandle);

  const deniedExport = await call("/api/account?export=1", { cookie: cookieA });
  assert.equal(deniedExport.response.status, 401);

  const stepUpRes = await call("/api/auth/step-up", {
    method: "POST",
    cookie: cookieA,
    body: { currentPassword: password },
  });
  assert.equal(stepUpRes.response.status, 200);

  const exportRes = await call("/api/account?export=1", {
    cookie: cookieA,
    headers: { "X-Step-Up-Token": stepUpRes.data.stepUpToken },
  });
  assert.equal(exportRes.response.status, 200);
  assert.equal(exportRes.data.exportData.account.email, emailA);

  const deniedDel = await call("/api/account", { method: "DELETE", cookie: cookieA });
  assert.equal(deniedDel.response.status, 401);

  const delRes = await call("/api/account", {
    method: "DELETE",
    cookie: cookieA,
    body: { currentPassword: password },
  });
  assert.equal(delRes.response.status, 200);
  assert.equal(delRes.data.deleted, true);

  const meAfter = await call("/api/auth/me", { cookie: cookieA });
  assert.equal(meAfter.data, null);
});
