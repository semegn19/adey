import { test } from "node:test";
import assert from "node:assert/strict";
import { setImmediate } from "node:timers/promises";
import { createApiClient } from "../src/lib/api-client.ts";
import { backendReadiness } from "../src/lib/backend-readiness.ts";

function browser(t) {
  const previous = globalThis.window;
  globalThis.window = { location: { origin: "https://app.example" } };
  backendReadiness.invalidate();
  t.after(() => { if (previous === undefined) delete globalThis.window; else globalThis.window = previous; });
}

test("login waits through startup before starting its request timer and sends credentials once", async (t) => {
  browser(t);
  t.mock.timers.enable({ apis: ["Date", "setTimeout"] });
  const started = Date.now();
  t.mock.method(globalThis, "fetch", async () => Response.json({ ready: Date.now() - started >= 60_000 }));
  let mutations = 0;
  const api = createApiClient({ baseUrl: "https://app.example/api", fetch: async (url, init) => {
    mutations++;
    assert.match(url, /\/auth\/login$/);
    assert.equal(init.method, "POST");
    assert.equal(init.signal.aborted, false);
    return Response.json({ error: "invalid_credentials" }, { status: 401 });
  } });
  const pending = assert.rejects(api.auth.signIn({ method: "email", email: "demo@example.test", password: "demo" }, { timeoutMs: 10 }), { code: "invalid_credentials" });
  await setImmediate();
  for (let i = 0; i < 30; i++) {
    assert.equal(mutations, 0);
    t.mock.timers.tick(2_000);
    await setImmediate();
  }
  await pending;
  assert.equal(mutations, 1);
});

test("aborting a queued mutation sends no credentials", async (t) => {
  browser(t);
  let release;
  t.mock.method(globalThis, "fetch", () => new Promise((resolve) => { release = resolve; }));
  let mutations = 0;
  const api = createApiClient({ baseUrl: "https://app.example/api", fetch: async () => { mutations++; return new Response(); } });
  const controller = new AbortController();
  const pending = assert.rejects(api.auth.signIn({ method: "email", email: "demo@example.test", password: "demo" }, { signal: controller.signal }), { code: "aborted" });
  controller.abort();
  await pending;
  release(Response.json({ ready: true }));
  await setImmediate();
  assert.equal(mutations, 0);
});

test("a failed application mutation is never automatically replayed", async (t) => {
  browser(t);
  t.mock.method(globalThis, "fetch", async () => Response.json({ ready: true }));
  let mutations = 0;
  const api = createApiClient({ baseUrl: "https://app.example/api", fetch: async () => {
    mutations++;
    return Response.json({ error: "unavailable" }, { status: 503 });
  } });
  await assert.rejects(api.auth.signIn({ method: "email", email: "demo@example.test", password: "demo" }), { code: "unavailable" });
  assert.equal(mutations, 1);
});

test("sign-out and quick lock bypass the startup wait", async (t) => {
  browser(t);
  t.mock.method(globalThis, "fetch", () => { assert.fail("exit must not probe backend readiness"); });
  let mutations = 0;
  const api = createApiClient({ baseUrl: "https://app.example/api", fetch: async () => { mutations++; return new Response(null, { status: 204 }); } });
  await api.auth.signOut();
  await api.auth.quickLock();
  assert.equal(mutations, 2);
});
