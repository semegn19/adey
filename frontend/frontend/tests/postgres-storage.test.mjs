import { after, before, test } from "node:test";
import assert from "node:assert/strict";
import { randomBytes, randomUUID } from "node:crypto";
import { createServer } from "node:http";
import { once } from "node:events";
import { execFile } from "node:child_process";
import { promisify } from "node:util";
import nextEnv from "@next/env";
import pg from "pg";
import { NextRequest } from "next/server";
import {
  database,
  databaseConfig,
  databaseSchema,
  parameterize,
  closeDatabase,
} from "../src/lib/database.ts";
import { migrateDatabase } from "../scripts/migrate-db.mjs";
import {
  consumeAuthLimit,
  getBffSession,
  deleteBffSession,
  deleteFrontendAccount,
  decryptSecret,
} from "../src/lib/auth-store.ts";
import { getFeatures, updateFeatures } from "../src/lib/feature-store.ts";
import {
  communityMutate,
  communitySnapshot,
} from "../src/lib/community-store.ts";
import { authenticatedSession, authFailure } from "../src/lib/auth-server.ts";
import { POST as register } from "../src/app/api/auth/register/route.ts";
import { POST as login } from "../src/app/api/auth/login/route.ts";
import { POST as logout } from "../src/app/api/auth/logout/route.ts";
import { POST as quickLock } from "../src/app/api/auth/quick-lock/route.ts";
import { POST as guest } from "../src/app/api/auth/guest/route.ts";
import { PATCH as updatePreferences } from "../src/app/api/preferences/route.ts";
import { logServerFailure } from "../src/lib/server-diagnostics.ts";

nextEnv.loadEnvConfig(process.cwd());
if (process.env.ADEY_STORAGE_TEST_DATABASE_URL)
  process.env.DATABASE_URL = process.env.ADEY_STORAGE_TEST_DATABASE_URL;
if (!process.env.DATABASE_URL)
  throw new Error(
    "Set ADEY_STORAGE_TEST_DATABASE_URL or DATABASE_URL to run PostgreSQL tests.",
  );
// Only this randomly generated schema is created and removed. No application rows are used.
const schema = `adey_test_${randomBytes(8).toString("hex")}`;
process.env.ADEY_DATABASE_SCHEMA = schema;
process.env.ADEY_AUTH_SECRET = randomBytes(32).toString("hex");
process.env.NODE_ENV = "production";
process.env.ADEY_APP_ORIGIN = "https://app.example.org";
process.env.ADEY_AUTH_DATA_DIR = "/proc/adey-no-local-writes";
process.env.ADEY_UI_PREVIEW = "false";

const users = new Map();
const access = new Map();
const refresh = new Map();
let rotations = 0;
let backendCalls = 0;
function tokens(user) {
  const a = randomUUID(),
    r = randomUUID();
  access.set(a, user);
  refresh.set(r, user);
  return {
    access_token: a,
    refresh_token: r,
    token_type: "bearer",
    expires_in: 900,
    user_id: user.id,
    public_profile_id: user.id,
    pseudonym_handle: user.pseudonym,
    roles: ["user"],
  };
}
const backend = createServer(async (req, res) => {
  backendCalls++;
  let raw = "";
  for await (const chunk of req) raw += chunk;
  const body = raw ? JSON.parse(raw) : {};
  const send = (status, data) => {
    res.writeHead(status, { "Content-Type": "application/json" });
    res.end(JSON.stringify(data));
  };
  if (req.url === "/api/v1/auth/register") {
    const identifier = body.email || body.phone;
    if (users.has(identifier))
      return send(409, { error: { code: "duplicate_account" } });
    const user = {
      id: randomUUID(),
      email: body.email ?? null,
      phone: body.phone ?? null,
      password: body.password,
      pseudonym:
        body.pseudonym_handle || `test_${randomBytes(4).toString("hex")}`,
    };
    users.set(identifier, user);
    return send(201, tokens(user));
  }
  if (req.url === "/api/v1/auth/login") {
    const user = users.get(body.identifier);
    if (!user || user.password !== body.password)
      return send(401, { error: { code: "invalid_credentials" } });
    return send(200, tokens(user));
  }
  if (req.url === "/api/v1/me/account") {
    const user = access.get(req.headers.authorization?.replace("Bearer ", ""));
    if (!user) return send(401, { error: { code: "invalid_token" } });
    return send(200, {
      id: user.id,
      email: user.email,
      phone: user.phone,
      roles: ["user"],
      is_fayda_verified_dummy: false,
      safety_pledge_accepted_at: null,
      preferred_lang: "en",
      camouflage_enabled: false,
    });
  }
  if (req.url === "/api/v1/auth/refresh") {
    const user = refresh.get(body.refresh_token);
    if (!user) return send(401, { error: { code: "invalid_refresh" } });
    refresh.delete(body.refresh_token);
    rotations++;
    await new Promise((resolve) => setTimeout(resolve, 100));
    return send(200, tokens(user));
  }
  if (req.url === "/api/v1/auth/logout") {
    refresh.delete(body.refresh_token);
    return send(200, { ok: true });
  }
  if (req.url === "/api/v1/auth/guest")
    return send(201, {
      guest_id: randomUUID(),
      guest_token: randomUUID(),
      token_type: "bearer",
      expires_in: 3600,
      preferred_lang: body.preferred_lang || "en",
    });
  return send(404, { error: { code: "not_found" } });
});

function request(path, body, cookie, origin = process.env.ADEY_APP_ORIGIN) {
  return new NextRequest(`${process.env.ADEY_APP_ORIGIN}${path}`, {
    method: body === undefined ? "GET" : "POST",
    headers: {
      Origin: origin,
      ...(body === undefined ? {} : { "Content-Type": "application/json" }),
      ...(cookie ? { Cookie: cookie } : {}),
    },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
}
function cookieOf(response) {
  return response.headers.get("set-cookie").split(";")[0];
}
const credentials = () => ({
  method: "email",
  email: `${randomUUID()}@example.org`,
  password: "Fictional test passphrase 2026!",
});
async function newUser() {
  const input = credentials();
  const response = await register(request("/api/auth/register", input));
  assert.equal(response.status, 201, await response.clone().text());
  return { input, cookie: cookieOf(response), session: await response.json() };
}

before(async () => {
  console.info(`Isolated PostgreSQL test schema: ${schema}`);
  await migrateDatabase();
  await migrateDatabase(); // idempotent and safe on existing schema
  backend.listen(0, "127.0.0.1");
  await once(backend, "listening");
  process.env.BACKEND_API_URL = `http://127.0.0.1:${backend.address().port}/api/v1`;
});
after(async () => {
  backend.closeAllConnections();
  await new Promise((resolve) => backend.close(resolve));
  await closeDatabase();
  // A fresh connection can clean up even if a tested runtime pool timed out.
  const cleanup = new pg.Client({
    ...databaseConfig(),
    connectionTimeoutMillis: 60_000,
    query_timeout: 60_000,
  });
  try {
    await cleanup.connect();
    // schema was generated above, never taken from environment or user input.
    await cleanup.query(`DROP SCHEMA IF EXISTS "${schema}" CASCADE`);
  } finally {
    await cleanup.end();
  }
});

test("PostgreSQL sessions support signup, login, restart persistence, logout and quick lock without writable disk", async () => {
  const { input, cookie, session } = await newUser();
  assert.ok(cookie.startsWith("__Host-adey_session="));
  assert.equal(session.user.email, input.email);
  assert.ok(!JSON.stringify(session).includes("access_token"));
  await closeDatabase();
  const current = await authenticatedSession(
    request("/api/auth/me", undefined, cookie),
  );
  assert.equal(current.session.user.id, session.user.id);
  const stored = await getBffSession(current.id, session.user.id);
  assert.ok(
    !stored.access_token_enc.includes(decryptSecret(stored.access_token_enc)),
  );
  assert.equal(typeof stored.expires_at, "number");
  assert.equal(await getBffSession(current.id, randomUUID()), undefined);
  const duplicate = await register(request("/api/auth/register", input));
  assert.equal(duplicate.status, 409);
  const bad = await login(
    request("/api/auth/login", { ...input, password: "incorrect" }),
  );
  assert.equal(bad.status, 401);
  const signedIn = await login(request("/api/auth/login", input));
  assert.equal(signedIn.status, 200);
  const active = cookieOf(signedIn);
  assert.equal(
    (await logout(request("/api/auth/logout", {}, active))).status,
    204,
  );
  assert.equal(
    await authenticatedSession(request("/api/auth/me", undefined, active)),
    null,
  );
  assert.equal(
    (await quickLock(request("/api/auth/quick-lock", {}, cookie))).status,
    204,
  );
  assert.equal(
    await authenticatedSession(request("/api/auth/me", undefined, cookie)),
    null,
  );
});

test("login, guest access, and unrelated preference updates preserve the chosen language", async () => {
  const { input } = await newUser();
  // The mock backend account defaults to English, like older seeded accounts.
  for (const language of ["en", "am", "om", "ti", "so"]) {
    const response = await login(request("/api/auth/login", input, `adey_language=${language}`));
    assert.equal(response.status, 200);
    assert.equal(response.cookies.get("adey_language").value, language);
    assert.equal((await response.json()).user.preferredLang, language);
    const cookie = `${cookieOf(response)}; adey_language=${language}`;
    await closeDatabase();
    const current = await authenticatedSession(request("/api/auth/me", undefined, cookie));
    assert.equal(current.session.user.preferredLang, language);
    const preferences = await updatePreferences(request("/api/preferences", { camouflageEnabled: false }, cookie));
    assert.equal(preferences.status, 200);
    assert.equal((await preferences.json()).language, language);
    assert.equal(preferences.cookies.get("adey_language").value, language);
    const signedOut = await logout(request("/api/auth/logout", {}, cookie));
    assert.equal(signedOut.status, 204);
    assert.equal(signedOut.cookies.get("adey_language"), undefined, "sign-out leaves the language preference intact");
    const visitor = await guest(request("/api/auth/guest", {}, `adey_language=${language}`));
    assert.equal(visitor.status, 201);
    assert.equal(visitor.cookies.get("adey_language").value, language);
    assert.equal((await visitor.json()).user.preferredLang, language);
  }
});

test("cross-origin requests are rejected before writing storage or calling upstream", async () => {
  const count = backendCalls;
  const response = await register(
    request(
      "/api/auth/register",
      credentials(),
      undefined,
      "https://untrusted.example",
    ),
  );
  assert.equal(response.status, 403);
  assert.equal(backendCalls, count);
});

test("guest sessions persist and expired or revoked sessions are rejected", async () => {
  const response = await guest(request("/api/auth/guest", {}));
  assert.equal(response.status, 201);
  const cookie = cookieOf(response);
  const current = await authenticatedSession(
    request("/api/auth/me", undefined, cookie),
  );
  assert.equal(current.session.user.isGuest, true);
  await database()
    .prepare("UPDATE bff_sessions SET expires_at=? WHERE id=?")
    .run(Date.now() - 1, current.id);
  assert.equal(
    await authenticatedSession(request("/api/auth/me", undefined, cookie)),
    null,
  );
});

test("shared rate limits are atomic across concurrent requests", async () => {
  const bucket = `test:${randomUUID()}`;
  const results = await Promise.all(
    Array.from({ length: 15 }, () => consumeAuthLimit(bucket, 5, 3600000)),
  );
  assert.equal(results.filter(Boolean).length, 5);
  await closeDatabase();
  assert.equal(await consumeAuthLimit(bucket, 5, 3600000), false);
});

test("sessions and refresh rotation coordinate across independent Node processes", async () => {
  const { cookie } = await newUser();
  const current = await authenticatedSession(
    request("/api/auth/me", undefined, cookie),
  );
  await database()
    .prepare("UPDATE bff_sessions SET access_expires_at=0 WHERE id=?")
    .run(current.id);
  const script = `import { NextRequest } from 'next/server';
    import { authenticatedSession } from './src/lib/auth-server.ts';
    import { closeDatabase } from './src/lib/database.ts';
    const result = await authenticatedSession(new NextRequest('https://app.example.org/api/auth/me', {headers:{Cookie:process.env.TEST_COOKIE}}));
    if (!result) process.exitCode=1;
    await closeDatabase();`;
  const baseline = rotations;
  await Promise.all(
    Array.from({ length: 2 }, () =>
      promisify(execFile)(
        process.execPath,
        [
          "--conditions=react-server",
          "--import",
          "tsx",
          "--input-type=module",
          "-e",
          script,
        ],
        { env: { ...process.env, TEST_COOKIE: cookie } },
      ),
    ),
  );
  assert.equal(rotations - baseline, 1);
  await deleteBffSession(current.id);
});

test("feature updates preserve encryption, idempotency and optimistic concurrency", async () => {
  const user = randomUUID(),
    other = randomUUID();
  assert.equal((await getFeatures(user)).version, 0);
  const id = randomUUID();
  const command = { type: "consent", enabled: true };
  const first = await updateFeatures(user, command, 0, id);
  assert.equal(first.version, 1);
  assert.equal((await updateFeatures(user, command, 0, id)).version, 1);
  const results = await Promise.allSettled([
    updateFeatures(user, { type: "mood", value: "good" }, 1, randomUUID()),
    updateFeatures(user, { type: "mood", value: "good" }, 1, randomUUID()),
  ]);
  assert.equal(results.filter((r) => r.status === "fulfilled").length, 1);
  assert.equal(
    results.find((r) => r.status === "rejected").reason.code,
    "changed",
  );
  assert.equal((await getFeatures(other)).version, 0);
  const stored = await database()
    .prepare("SELECT payload FROM feature_workspaces WHERE user_id=?")
    .get(user);
  assert.ok(!stored.payload.includes('"consent"'));
});

test("community data persists with membership, blocking and encrypted conversations", async () => {
  const a = (await newUser()).session.user.id,
    b = (await newUser()).session.user.id;
  const mutate = (user, command) =>
    communityMutate(user, command, randomUUID());
  await mutate(a, { type: "join", circle: 0, joined: true });
  await mutate(b, { type: "join", circle: 0, joined: true });
  await mutate(a, {
    type: "post",
    circle: 0,
    title: "Test post",
    body: "Fictional test content",
  });
  let snapshot = await communitySnapshot(b, { circle: 0 });
  assert.equal(snapshot.posts[0].author.id, a);
  await mutate(b, {
    type: "reply",
    postId: snapshot.posts[0].id,
    body: "Test reply",
  });
  await mutate(a, { type: "requestChat", memberId: b });
  snapshot = await communitySnapshot(b);
  const threadId = snapshot.threads[0].id;
  await mutate(b, { type: "chatDecision", threadId, accept: true });
  await mutate(a, { type: "message", threadId, body: "Private test message" });
  await closeDatabase();
  snapshot = await communitySnapshot(b, { thread: threadId });
  assert.equal(snapshot.messages[0].body, "Private test message");
  const raw = await database()
    .prepare("SELECT payload FROM community_messages WHERE thread_id=?")
    .get(threadId);
  assert.ok(!raw.payload.includes("Private test message"));
  await mutate(b, { type: "block", memberId: a });
  assert.equal((await communitySnapshot(b, { circle: 0 })).posts.length, 0);
  await assert.rejects(
    mutate(a, { type: "message", threadId, body: "Blocked" }),
    (e) => e.code === "member_unavailable",
  );
});

test("configuration preserves verified TLS and diagnostics never log secrets", () => {
  const saved = process.env.DATABASE_URL;
  process.env.DATABASE_URL =
    "postgresql+asyncpg://user:fake-secret@host.pooler.supabase.com:5432/postgres?sslmode=require";
  const config = databaseConfig();
  assert.equal(new URL(config.connectionString).protocol, "postgresql:");
  assert.equal(config.ssl.rejectUnauthorized, true);
  assert.ok(config.ssl.ca.length);
  process.env.DATABASE_URL = saved;
  assert.equal(
    parameterize("SELECT '?' AS literal, ? AS parameter"),
    "SELECT '?' AS literal, $1 AS parameter",
  );
  const savedSchema = process.env.ADEY_DATABASE_SCHEMA;
  process.env.ADEY_DATABASE_SCHEMA = "public";
  assert.throws(databaseSchema);
  process.env.ADEY_DATABASE_SCHEMA = savedSchema;
  const logs = [],
    original = console.error;
  console.error = (...args) => logs.push(args);
  try {
    const error = Object.assign(new Error("password=fake-secret"), {
      code: "ECONNREFUSED",
      detail: "private-data",
    });
    assert.equal(authFailure(error).status, 503);
    logServerFailure("backend_fetch", error);
  } finally {
    console.error = original;
  }
  assert.match(JSON.stringify(logs), /ECONNREFUSED/);
  assert.doesNotMatch(JSON.stringify(logs), /fake-secret|private-data/);
});

test("account cleanup removes all sessions and dependent frontend data only for that account", async () => {
  const { input, cookie, session } = await newUser();
  const other = await newUser();
  const second = cookieOf(await login(request("/api/auth/login", input)));
  await updateFeatures(
    session.user.id,
    { type: "consent", enabled: true },
    0,
    randomUUID(),
  );
  await communityMutate(
    session.user.id,
    { type: "join", circle: 0, joined: true },
    randomUUID(),
  );
  await deleteFrontendAccount(session.user.id);
  assert.equal(
    await authenticatedSession(request("/api/auth/me", undefined, cookie)),
    null,
  );
  assert.equal(
    await authenticatedSession(request("/api/auth/me", undefined, second)),
    null,
  );
  assert.equal((await getFeatures(session.user.id)).version, 0);
  assert.equal(
    await database()
      .prepare("SELECT 1 FROM community_memberships WHERE user_id=?")
      .get(session.user.id),
    undefined,
  );
  assert.ok(
    await authenticatedSession(
      request("/api/auth/me", undefined, other.cookie),
    ),
  );
});
