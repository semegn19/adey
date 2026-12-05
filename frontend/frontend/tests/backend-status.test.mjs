import { test } from "node:test";
import assert from "node:assert/strict";
import { GET } from "../src/app/api/backend-status/route.ts";

test("health probes use the backend root and expose only readiness without cookies", async (t) => {
  const previous = process.env.BACKEND_API_URL;
  process.env.BACKEND_API_URL = "https://backend.example/api/v1";
  t.after(() => { if (previous === undefined) delete process.env.BACKEND_API_URL; else process.env.BACKEND_API_URL = previous; });
  t.mock.method(globalThis, "fetch", async (url, init) => {
    assert.equal(String(url), "https://backend.example/health");
    assert.equal(init.cache, "no-store");
    assert.equal(init.redirect, "error");
    assert.equal(init.headers.Cookie, undefined);
    assert.equal(init.headers.Authorization, undefined);
    return Response.json({ status: "ok", database: "connected", env: "private" });
  });
  const response = await GET();
  assert.equal(response.status, 200);
  assert.match(response.headers.get("cache-control"), /no-store/);
  assert.deepEqual(await response.json(), { ready: true });
});

test("an unreachable or unhealthy backend returns a retryable response, not internal details", async (t) => {
  for (const reply of [
    () => { throw new Error("secret network information"); },
    () => new Response("Booting", { status: 503 }),
    () => Response.json({ status: "ok", database: "disconnected" }),
    () => new Response("<html>Starting</html>"),
  ]) {
    const mock = t.mock.method(globalThis, "fetch", reply);
    const response = await GET();
    assert.equal(response.status, 503);
    assert.equal(response.headers.get("retry-after"), "2");
    assert.deepEqual(await response.json(), { ready: false });
    mock.mock.restore();
  }
});

test("the Vercel probe stops waiting after eight seconds", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  let signal;
  t.mock.method(globalThis, "fetch", async (_url, init) => {
    signal = init.signal;
    return new Promise((_resolve, reject) => signal.addEventListener("abort", () => reject(new Error("timeout"))));
  });
  const pending = GET();
  t.mock.timers.tick(8_000);
  assert.equal(signal.aborted, true);
  assert.equal((await pending).status, 503);
});
