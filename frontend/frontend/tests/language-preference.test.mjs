import { test } from "node:test";
import assert from "node:assert/strict";
import { readLanguagePreference, saveLanguagePreference, subscribeLanguagePreference } from "../src/lib/language-preference.ts";

function browser(t, initialCookie = "") {
  const previous = { document: globalThis.document, window: globalThis.window, location: globalThis.location };
  let cookie = initialCookie;
  let written;
  globalThis.document = {
    get cookie() { return cookie; },
    set cookie(value) { written = value; cookie = value.split(";")[0]; },
  };
  globalThis.window = new EventTarget();
  globalThis.location = { protocol: "https:" };
  t.after(() => {
    for (const [name, value] of Object.entries(previous)) {
      if (value === undefined) delete globalThis[name];
      else globalThis[name] = value;
    }
  });
  return { written: () => written, setCookie: (value) => { cookie = value; } };
}

test("every supported choice persists for a year and survives a fresh page", (t) => {
  const page = browser(t);
  for (const language of ["en", "am", "om", "ti", "so"]) {
    saveLanguagePreference(language);
    assert.equal(readLanguagePreference(), language);
    assert.match(page.written(), /Path=\//);
    assert.match(page.written(), /Max-Age=31536000/);
    assert.match(page.written(), /SameSite=Lax/);
    assert.match(page.written(), /; Secure$/);
    globalThis.window = new EventTarget();
    assert.equal(readLanguagePreference(), language, "a new page reads the saved cookie, not an in-memory default");
  }
});

test("invalid preferences fall back without overwriting a valid existing choice", (t) => {
  const page = browser(t, "other=1;adey_language=ti; session=opaque");
  assert.equal(readLanguagePreference(), "ti");
  saveLanguagePreference("invalid; Path=/");
  assert.equal(page.written(), undefined);
  assert.equal(readLanguagePreference(), "ti");
  for (const cookie of ["", "adey_language=xx", "adey_language=", "unrelated_adey_language=am"]) {
    page.setCookie(cookie);
    assert.equal(readLanguagePreference(), undefined);
  }
});

test("cached pages react to choices and read changes from another tab when focused", (t) => {
  const page = browser(t);
  const seen = [];
  const unsubscribe = subscribeLanguagePreference(() => seen.push(readLanguagePreference()));
  saveLanguagePreference("am");
  page.setCookie("adey_language=so");
  window.dispatchEvent(new Event("focus"));
  page.setCookie("adey_language=om");
  window.dispatchEvent(new Event("pageshow"));
  assert.deepEqual(seen, ["am", "so", "om"]);
  unsubscribe();
  saveLanguagePreference("ti");
  window.dispatchEvent(new Event("focus"));
  assert.equal(seen.length, 3);
});

test("server rendering does not require browser globals", () => {
  assert.equal(readLanguagePreference(), undefined);
  assert.doesNotThrow(() => saveLanguagePreference("am"));
});
