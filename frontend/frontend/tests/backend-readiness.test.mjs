import { test } from "node:test";
import assert from "node:assert/strict";
import { setImmediate } from "node:timers/promises";
import { createBackendReadiness } from "../src/lib/backend-readiness.ts";

const ready = () => Response.json({ ready: true });
const sleeping = () => Response.json({ ready: false }, { status: 503 });
async function tick(t, ms) {
  t.mock.timers.tick(ms);
  await setImmediate();
}

test("a minute-long startup shares probes, shows a notice, then releases all callers", async (t) => {
  t.mock.timers.enable({ apis: ["Date", "setTimeout"] });
  let probes = 0;
  const states = [];
  const started = Date.now();
  const readiness = createBackendReadiness({ fetch: async (url, init) => {
    assert.equal(url, "/api/backend-status");
    assert.equal(init.method, "GET");
    assert.equal(init.credentials, "omit");
    probes++;
    return Date.now() - started >= 60_000 ? ready() : sleeping();
  } });
  readiness.subscribe(() => states.push(readiness.getSnapshot()));
  const first = readiness.ensure();
  const second = readiness.ensure();
  assert.equal(first, second);
  await tick(t, 0);
  await tick(t, 1_500);
  assert.equal(readiness.getSnapshot(), "waking");
  for (let i = 0; i < 30; i++) await tick(t, 2_000);
  await Promise.all([first, second]);
  assert.deepEqual(states, ["checking", "waking", "ready"]);
  const previous = probes;
  await readiness.ensure();
  assert.equal(probes, previous, "warm requests reuse readiness");
  await tick(t, 60_001);
  await readiness.ensure();
  assert.equal(probes, previous + 1, "an idle tab checks again before its next request");
});

test("an aborted waiter never cancels another caller's startup", async () => {
  let finish;
  const readiness = createBackendReadiness({ fetch: () => new Promise((resolve) => { finish = resolve; }) });
  const controller = new AbortController();
  const cancelled = readiness.ensure(controller.signal);
  const active = readiness.ensure();
  controller.abort();
  await assert.rejects(cancelled, { code: "aborted" });
  finish(ready());
  await active;
  assert.equal(readiness.getSnapshot(), "ready");
});

test("startup has a deadline and supports a fresh manual retry", async (t) => {
  t.mock.timers.enable({ apis: ["Date", "setTimeout"] });
  let available = false;
  const readiness = createBackendReadiness({ waitMs: 6_000, fetch: async () => available ? ready() : sleeping() });
  const failure = assert.rejects(readiness.ensure(), { code: "backend_unavailable" });
  await tick(t, 0);
  for (let i = 0; i < 3; i++) await tick(t, 2_000);
  await failure;
  assert.equal(readiness.getSnapshot(), "unavailable");
  available = true;
  await readiness.ensure();
  assert.equal(readiness.getSnapshot(), "ready");
});

test("hung probes are cancelled and malformed startup pages never count as ready", async (t) => {
  t.mock.timers.enable({ apis: ["Date", "setTimeout"] });
  let calls = 0;
  let aborted = false;
  const readiness = createBackendReadiness({ fetch: async (_url, { signal }) => {
    calls++;
    if (calls === 1) return new Promise((_resolve, reject) => {
      signal.addEventListener("abort", () => { aborted = true; reject(new Error("aborted")); });
    });
    if (calls === 2) return new Response("<html>Starting</html>");
    if (calls === 3) return Response.json({ ready: "true" });
    return ready();
  } });
  const pending = readiness.ensure();
  await tick(t, 12_000);
  assert.equal(aborted, true);
  for (let i = 0; i < 3; i++) await tick(t, 2_000);
  await pending;
  assert.equal(calls, 4);
});
