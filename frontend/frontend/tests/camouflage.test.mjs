import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import {
  clearCoverCookie,
  consumeUnlockTarget,
  hasCoverCookie,
  isSafeDashboardPath,
  saveUnlockTarget,
  setCoverCookie,
} from "../src/lib/camouflage.ts";

function browser(t, initialCookie = "") {
  const previous = {
    document: globalThis.document,
    location: globalThis.location,
    sessionStorage: globalThis.sessionStorage,
  };
  let cookie = initialCookie;
  let written;
  const store = new Map();
  globalThis.document = {
    get cookie() {
      return cookie;
    },
    set cookie(value) {
      written = value;
      const pair = value.split(";")[0];
      if (/Max-Age=0/u.test(value)) {
        cookie = "";
      } else {
        cookie = pair;
      }
    },
  };
  globalThis.location = { protocol: "https:" };
  globalThis.sessionStorage = {
    getItem: (key) => store.get(key) ?? null,
    setItem: (key, value) => store.set(key, String(value)),
    removeItem: (key) => store.delete(key),
  };
  t.after(() => {
    for (const [name, value] of Object.entries(previous)) {
      if (value === undefined) delete globalThis[name];
      else globalThis[name] = value;
    }
  });
  return { written: () => written };
}

test("cover cookie helpers set, detect, and clear adey_cover safely", (t) => {
  const page = browser(t);
  assert.equal(hasCoverCookie(), false);
  setCoverCookie();
  assert.equal(hasCoverCookie(), true);
  assert.match(page.written(), /^adey_cover=1;/);
  assert.match(page.written(), /Path=\//);
  assert.match(page.written(), /SameSite=Lax/);
  assert.match(page.written(), /; Secure$/);
  clearCoverCookie();
  assert.equal(hasCoverCookie(), false);
  assert.match(page.written(), /Max-Age=0/);
});

test("unlock target saves safe dashboard subpaths and rejects unsafe URLs", (t) => {
  browser(t);
  assert.equal(isSafeDashboardPath("/dashboard"), true);
  assert.equal(isSafeDashboardPath("/dashboard/partner"), true);
  assert.equal(isSafeDashboardPath("//evil.example"), false);
  assert.equal(isSafeDashboardPath("https://evil.example"), false);
  assert.equal(isSafeDashboardPath("/dashboard\\evil"), false);

  saveUnlockTarget("/dashboard/partner");
  assert.equal(consumeUnlockTarget(), "/dashboard/partner");
  assert.equal(consumeUnlockTarget(), "/dashboard");

  saveUnlockTarget("https://evil.example");
  assert.equal(consumeUnlockTarget(), "/dashboard");
});

test("sign-in route, auth context, middleware, and shell enforce camouflage on sign-in and tab/app switch", () => {
  const loginRoute = readFileSync(new URL("../src/app/api/auth/login/route.ts", import.meta.url), "utf8");
  const authContext = readFileSync(new URL("../src/context/AuthContext.tsx", import.meta.url), "utf8");
  const appShell = readFileSync(new URL("../src/components/protected/app-shell.tsx", import.meta.url), "utf8");
  const middleware = readFileSync(new URL("../src/middleware.ts", import.meta.url), "utf8");

  assert.match(loginRoute, /cookies\.set\("adey_cover", "1"/);
  assert.match(authContext, /setCoverCookie\(\);\s*router\.replace\("\/calendar"\);/);
  assert.match(middleware, /request\.cookies\.get\("adey_cover"\)\?\.value === "1"/);
  assert.match(appShell, /document\.addEventListener\("visibilitychange", onVisibility\)/);
  assert.match(appShell, /window\.addEventListener\("blur", onBlur\)/);
  assert.match(appShell, /window\.addEventListener\("pagehide", onPageHide\)/);
  assert.doesNotMatch(appShell, /showWorkspace/);
});
