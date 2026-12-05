/**
 * Phase 1 Live BFF Integration Test (Next.js BFF <-> FastAPI Backend).
 * Requires:
 *   ADEY_AUTH_TEST_URL=http://127.0.0.1:3005 (running Next.js pointing at FastAPI)
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";

const base = process.env.ADEY_AUTH_TEST_URL;
if (!base || !["127.0.0.1", "localhost", "[::1]"].includes(new URL(base).hostname)) {
  throw new Error("Set ADEY_AUTH_TEST_URL to an isolated loopback Next.js test server.");
}

async function call(path, { method = "GET", body, cookie, origin = base, headers = {} } = {}) {
  const response = await fetch(new URL(path, base), {
    method,
    redirect: "manual",
    headers: {
      ...(cookie ? { Cookie: cookie } : {}),
      ...(method === "GET" ? {} : { Origin: origin }),
      ...(body === undefined ? {} : { "Content-Type": "application/json" }),
      ...headers,
    },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const text = await response.text();
  let data;
  try {
    data = JSON.parse(text);
  } catch {
    data = text;
  }
  return {
    response,
    data,
    cookie: response.headers.get("set-cookie")?.split(";")[0],
  };
}

test("Phase 1 BFF: guest access, FastAPI register/login, roles, pledge, logout & quick-lock", async () => {
  // 1. Unauthenticated /api/auth/me -> null
  let res = await call("/api/auth/me");
  assert.equal(res.response.status, 200);
  assert.equal(res.data, null);

  // 2. Guest-allowed public dashboard pages vs restricted pages
  for (const pub of ["/dashboard/guidelines", "/dashboard/home", "/dashboard/ask", "/dashboard/circles"]) {
    const r = await call(pub);
    assert.equal(r.response.status, 200, `${pub} should allow guest access`);
  }
  for (const priv of ["/dashboard/emergency", "/dashboard/incidents", "/dashboard/space"]) {
    const r = await call(priv);
    assert.equal(r.response.status, 307, `${priv} should redirect anonymous users`);
    assert.equal(new URL(r.response.headers.get("location"), base).pathname, "/signin");
  }

  // 3. Guest BFF session via FastAPI /auth/guest
  res = await call("/api/auth/guest", { method: "POST", body: { preferred_lang: "am" } });
  assert.equal(res.response.status, 201);
  const guestCookie = res.cookie;
  assert.ok(guestCookie);
  assert.equal(res.data.user.isGuest, true);
  assert.deepEqual(res.data.user.roles, ["guest"]);
  assert.equal(res.data.user.preferredLang, "am");
  assert.equal("access_token" in res.data, false);
  assert.equal("guest_token" in res.data, false);

  // Guest can open /signin, /signup, /dashboard/guidelines, and /api/features, but NOT /dashboard/emergency
  assert.equal((await call("/signin", { cookie: guestCookie })).response.status, 200);
  assert.equal((await call("/signup", { cookie: guestCookie })).response.status, 200);
  assert.equal((await call("/dashboard/guidelines", { cookie: guestCookie })).response.status, 200);
  assert.equal((await call("/api/features", { cookie: guestCookie })).response.status, 200);
  const guestPriv = await call("/dashboard/emergency", { cookie: guestCookie });
  assert.equal(guestPriv.response.status, 307);
  assert.equal(new URL(guestPriv.response.headers.get("location"), base).pathname, "/signin");

  // 4. Register via FastAPI (email + phone) + CSRF & duplicate checks
  const email = `bff-${randomUUID()}@example.org`;
  const password = "Strong BFF Passphrase 2026!";
  const credentials = { method: "email", email, password };

  assert.equal(
    (await call("/api/auth/register", { method: "POST", body: credentials, origin: "https://evil.example" }))
      .response.status,
    403,
  );
  res = await call("/api/auth/register", {
    method: "POST",
    body: { ...credentials, displayName: "Selam Test" },
    headers: { "X-Forwarded-For": "10.88.1.1" },
  });
  assert.equal(res.response.status, 201);
  const userCookie = res.cookie;
  assert.ok(userCookie);
  assert.equal(res.data.user.isGuest, false);
  assert.equal(res.data.user.email, email);
  assert.ok(res.data.user.publicProfileId);
  assert.ok(res.data.user.pseudonymHandle);
  assert.ok(res.data.user.roles.includes("user"));
  assert.ok(!JSON.stringify(res.data).includes(password));

  // Authenticated registered user redirects away from /signin and can open /dashboard/emergency
  assert.equal((await call("/signin", { cookie: userCookie })).response.status, 307);
  assert.equal((await call("/dashboard/emergency", { cookie: userCookie })).response.status, 200);

  // Duplicate registration returns 409 registration_unavailable
  const dup = await call("/api/auth/register", {
    method: "POST",
    body: credentials,
    headers: { "X-Forwarded-For": "10.88.1.2" },
  });
  assert.equal(dup.response.status, 409);
  assert.equal(dup.data.error, "registration_unavailable");

  // Phone registration
  const phone = `+2519${Date.now().toString().slice(-8)}`;
  const pReg = await call("/api/auth/register", {
    method: "POST",
    body: { method: "phone", phoneNumber: phone, password },
    headers: { "X-Forwarded-For": "10.88.1.3" },
  });
  assert.equal(pReg.response.status, 201);
  assert.equal(pReg.data.user.phoneNumber, phone);
  await call("/api/auth/logout", { method: "POST", cookie: pReg.cookie });

  // 5. Logout revokes backend token + clears cookie
  const lo = await call("/api/auth/logout", { method: "POST", cookie: userCookie });
  assert.equal(lo.response.status, 204);
  assert.match(lo.response.headers.get("set-cookie"), /Max-Age=0/i);
  assert.equal((await call("/api/auth/me", { cookie: userCookie })).data, null);

  // 6. Seeded admin roles + Fayda dummy flag + safety pledge + quick-lock
  const adminLogin = await call("/api/auth/login", {
    method: "POST",
    body: { method: "email", email: "admin@bruhenat.local", password: "AdminDemo!2026" },
    headers: { "X-Forwarded-For": "10.88.1.4" },
  });
  assert.equal(adminLogin.response.status, 200);
  assert.ok(adminLogin.data.user.roles.includes("admin"));
  assert.ok(adminLogin.data.user.roles.includes("human_verifier"));
  assert.ok(adminLogin.data.user.roles.includes("moderator"));
  await call("/api/auth/logout", { method: "POST", cookie: adminLogin.cookie });

  const faydaLogin = await call("/api/auth/login", {
    method: "POST",
    body: { method: "phone", phoneNumber: "+251911000101", password: "BuddyDemo!2026" },
    headers: { "X-Forwarded-For": "10.88.1.5" },
  });
  assert.equal(faydaLogin.response.status, 200);
  assert.equal(faydaLogin.data.user.isFaydaVerified, true);

  const pledge = await call("/api/auth/safety-pledge", {
    method: "POST",
    cookie: faydaLogin.cookie,
    headers: { "X-Forwarded-For": "10.88.1.5" },
  });
  assert.equal(pledge.response.status, 200);
  assert.ok(pledge.data.accepted_at);
  const meAfterPledge = await call("/api/auth/me", { cookie: faydaLogin.cookie });
  assert.equal(meAfterPledge.data.user.safetyPledgeAcceptedAt, pledge.data.accepted_at);

  const ql = await call("/api/auth/quick-lock", {
    method: "POST",
    cookie: faydaLogin.cookie,
    headers: { "X-Forwarded-For": "10.88.1.5" },
  });
  assert.equal(ql.response.status, 204);
  assert.equal((await call("/api/auth/me", { cookie: faydaLogin.cookie })).data, null);

  // 7. Brute-force lockout propagated as 429 try_later
  const bfIp = `10.88.99.${Math.floor(Math.random() * 200) + 1}`;
  for (let i = 0; i < 5; i++) {
    const bad = await call("/api/auth/login", {
      method: "POST",
      body: { method: "email", email: "admin@bruhenat.local", password: "WrongPassword!" },
      headers: { "X-Forwarded-For": bfIp },
    });
    assert.equal(bad.response.status, 401);
    assert.equal(bad.data.error, "invalid_credentials");
  }
  const locked = await call("/api/auth/login", {
    method: "POST",
    body: { method: "email", email: "admin@bruhenat.local", password: "AdminDemo!2026" },
    headers: { "X-Forwarded-For": bfIp },
  });
  assert.equal(locked.response.status, 429);
  assert.equal(locked.data.error, "try_later");
  assert.ok(locked.response.headers.get("retry-after"));

  // 8. Non-enumerating password reset returns identical 202 for unknown/known accounts
  const resetIp = `10.88.77.${Math.floor(Math.random() * 200) + 1}`;
  const resetUnknown = await call("/api/auth/password-reset/request", {
    method: "POST",
    body: { method: "email", email: "nonexistent-reset@example.org" },
    headers: { "X-Forwarded-For": resetIp },
  });
  const resetKnown = await call("/api/auth/password-reset/request", {
    method: "POST",
    body: { method: "email", email: "admin@bruhenat.local" },
    headers: { "X-Forwarded-For": resetIp },
  });
  assert.equal(resetUnknown.response.status, 202);
  assert.equal(resetKnown.response.status, 202);
  assert.deepEqual(resetUnknown.data, resetKnown.data);
});
