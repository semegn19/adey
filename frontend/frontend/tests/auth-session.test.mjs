/** Run against isolated local test servers; never point this at a real account store. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";
import { readFile } from "node:fs/promises";
import { SignJWT } from "jose";

const base = process.env.ADEY_AUTH_TEST_URL;
if (!base || !["127.0.0.1", "localhost", "[::1]"].includes(new URL(base).hostname)) {
  throw new Error("Set ADEY_AUTH_TEST_URL to an isolated loopback Next.js test server.");
}

async function call(path, { method = "GET", body, cookie, origin = base, headers = {} } = {}) {
  const response = await fetch(new URL(path, base), { method, redirect: "manual",
    headers: { ...(cookie ? { Cookie: cookie } : {}), ...(method === "GET" ? {} : { Origin: origin }),
      ...(body === undefined ? {} : { "Content-Type": "application/json" }), ...headers },
    body: body === undefined ? undefined : JSON.stringify(body) });
  const text = await response.text(); let data;
  try { data = JSON.parse(text); } catch { data = text; }
  return { response, data, cookie: response.headers.get("set-cookie")?.split(";")[0] };
}

test("account sessions, redirects, revocation and authenticated support proxy", async () => {
  const email = `auth-test-${randomUUID()}@example.org`, password = "A test-only password 17!";
  const credentials = { method: "email", email, password };
  let result = await call("/api/auth/me"); assert.equal(result.data, null);
  result = await call("/dashboard/private"); assert.equal(result.response.status, 307); assert.equal(new URL(result.response.headers.get("location"), base).pathname, "/signin");
  result = await call("/api/proxy/support/config"); assert.equal(result.response.status, 401);
  result = await call("/api/auth/register", { method: "POST", body: credentials, origin: "https://attacker.example" }); assert.equal(result.response.status, 403);
  result = await call("/api/auth/register", { method: "POST", body: { ...credentials, role: "admin" } }); assert.equal(result.response.status, 400);
  result = await call("/api/auth/register", { method: "POST", body: { ...credentials, password: "short" } }); assert.equal(result.response.status, 400);
  result = await call("/api/auth/register", { method: "POST", body: { ...credentials, displayName: "Test user" } });
  assert.equal(result.response.status, 201); const cookie = result.cookie, userId = result.data.user.id;
  assert.ok(cookie); assert.equal(result.data.user.email, email);
  const setCookie = result.response.headers.get("set-cookie");
  if (cookie.startsWith("__Host-")) assert.match(setCookie, /Secure/i);
  assert.match(setCookie, /HttpOnly/i); assert.match(setCookie, /SameSite=lax/i); assert.match(setCookie, /Path=\//i);
  assert.match(result.response.headers.get("cache-control"), /no-store/);
  assert.deepEqual(Object.keys(result.data).sort(), ["expiresAt", "user"]);
  assert.ok(!JSON.stringify(result.data).includes(password));
  for (const path of ["/signin", "/signup"]) {
    const redirect = await call(path, { cookie }); assert.equal(redirect.response.status, 307);
    assert.equal(new URL(redirect.response.headers.get("location"), base).pathname, "/dashboard");
  }
  result = await call("/api/auth/me", { cookie }); assert.equal(result.data.user.id, userId);
  result = await call("/api/auth/register", { method: "POST", body: credentials }); assert.equal(result.response.status, 409);
  result = await call("/api/auth/login", { method: "POST", body: { ...credentials, password: "wrong" } }); assert.equal(result.response.status, 401);
  assert.equal(result.data.error, "invalid_credentials");
  const tampered = cookie.slice(0, -6) + "AAAAAA";
  result = await call("/api/auth/me", { cookie: tampered }); assert.equal(result.data, null);
  result = await call("/dashboard", { cookie: tampered }); assert.equal(result.response.status, 307);
  result = await call("/api/proxy/support/config", { cookie: tampered }); assert.equal(result.response.status, 401);
  result = await call("/api/auth/logout", { method: "POST", cookie, origin: "https://attacker.example" }); assert.equal(result.response.status, 403);
  result = await call("/api/auth/me", { cookie }); assert.equal(result.data.user.id, userId);

  result = await call("/api/proxy/support/config", { cookie }); assert.equal(result.response.status, 200); assert.equal(result.data.connected, true);
  result = await call("/api/proxy/auth/login", { method: "POST", cookie, body: credentials }); assert.equal(result.response.status, 404);
  result = await call("/api/proxy/support/config?url=https://attacker.example", { cookie }); assert.equal(result.response.status, 400);
  result = await call("/api/proxy/support/partner", { cookie, headers: { "oai-authenticated-user-id": "admin", "oai-authenticated-user-email": "admin@example.org" } }); assert.equal(result.response.status, 403);
  const recovery = randomUUID().replaceAll("-", "") + randomUUID().replaceAll("-", "");
  const recoveryHeaders = { Authorization: `Bearer ${recovery}` };
  result = await call("/api/proxy/support/requests", { method: "POST", cookie, headers: recoveryHeaders,
    body: { need: "legal", scenario: "online", consent: true, synthetic: true } }); assert.equal(result.response.status, 201);
  assert.equal(result.data.status, "received"); assert.equal(result.response.headers.get("set-cookie"), null);
  result = await call("/api/proxy/support/request", { cookie, headers: recoveryHeaders }); assert.equal(result.response.status, 200);
  result = await call("/api/proxy/support/request", { method: "DELETE", cookie, headers: recoveryHeaders }); assert.equal(result.data.deleted, true);

  result = await call("/api/auth/logout", { method: "POST", cookie }); assert.equal(result.response.status, 204);
  assert.match(result.response.headers.get("set-cookie"), /Max-Age=0/i);
  result = await call("/api/auth/me", { cookie }); assert.equal(result.data, null);
  result = await call("/api/proxy/support/config", { cookie }); assert.equal(result.response.status, 401);
  result = await call("/dashboard", { cookie }); assert.equal(result.response.status, 307);
  result = await call("/api/auth/login", { method: "POST", body: { ...credentials, email: email.toUpperCase() } });
  assert.equal(result.response.status, 200); assert.notEqual(result.cookie, cookie); const freshCookie = result.cookie;
  const phone = { method: "phone", phoneNumber: `+2519${Date.now().toString().slice(-8)}`, password };
  result = await call("/api/auth/register", { method: "POST", body: phone }); assert.equal(result.response.status, 201); const phoneCookie = result.cookie;
  assert.equal(result.data.user.phoneNumber, phone.phoneNumber); assert.equal(result.data.user.email, null);
  result = await call("/api/auth/login", { method: "POST", body: phone, cookie: phoneCookie }); assert.equal(result.response.status, 200);
  const replacement = result.cookie; result = await call("/api/auth/me", { cookie: phoneCookie }); assert.equal(result.data, null);
  await call("/api/auth/logout", { method: "POST", cookie: replacement });

  const unknown = { ...credentials, email: `unknown-${randomUUID()}@example.org` };
  for (let i = 0; i < 10; i++) { result = await call("/api/auth/login", { method: "POST", body: unknown }); assert.equal(result.response.status, 401); }
  result = await call("/api/auth/login", { method: "POST", body: unknown }); assert.equal(result.response.status, 429);
  assert.ok(result.response.headers.get("retry-after"));

  if (process.env.ADEY_AUTH_TEST_KEY_FILE) {
    const key = await readFile(process.env.ADEY_AUTH_TEST_KEY_FILE);
    const jwt = freshCookie.split("=")[1]; const claims = JSON.parse(Buffer.from(jwt.split(".")[1], "base64url").toString());
    const expired = await new SignJWT({}).setProtectedHeader({ alg: "HS256", typ: "JWT" }).setIssuer("adey-auth").setAudience("adey-web")
      .setSubject(claims.sub).setJti(claims.jti).setIssuedAt(Math.floor(Date.now() / 1000) - 120).setExpirationTime(Math.floor(Date.now() / 1000) - 60).sign(key);
    result = await call("/dashboard", { cookie: `adey_session=${expired}` }); assert.equal(result.response.status, 307);
    result = await call("/api/auth/me", { cookie: `adey_session=${expired}` }); assert.equal(result.data, null);
    const wrongIssuer = await new SignJWT({}).setProtectedHeader({ alg: "HS256", typ: "JWT" }).setIssuer("another-app").setAudience("adey-web")
      .setSubject(claims.sub).setJti(claims.jti).setIssuedAt().setExpirationTime("1h").sign(key);
    result = await call("/api/proxy/support/config", { cookie: `adey_session=${wrongIssuer}` }); assert.equal(result.response.status, 401);
  }
  await call("/api/auth/logout", { method: "POST", cookie: freshCookie });
});
