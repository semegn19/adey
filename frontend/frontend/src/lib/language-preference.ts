import type { Language } from "./i18n";

const supported = new Set<string>(["en", "am", "om", "ti", "so"]);

/** Keep one durable preference shared by browser navigation and server rendering. */
export function readLanguagePreference(): Language | undefined {
  if (typeof document === "undefined") return undefined;
  const value = document.cookie.split(";").map((part) => part.trim())
    .find((part) => part.startsWith("adey_language="))?.slice("adey_language=".length);
  return value && supported.has(value) ? value as Language : undefined;
}

export function saveLanguagePreference(language: Language): void {
  if (!supported.has(language) || typeof document === "undefined") return;
  document.cookie = `adey_language=${language}; Path=/; SameSite=Lax; Max-Age=31536000${location.protocol === "https:" ? "; Secure" : ""}`;
  window.dispatchEvent(new Event("adey:language"));
}

export function subscribeLanguagePreference(listener: () => void): () => void {
  window.addEventListener("adey:language", listener);
  window.addEventListener("focus", listener);
  window.addEventListener("pageshow", listener);
  return () => {
    window.removeEventListener("adey:language", listener);
    window.removeEventListener("focus", listener);
    window.removeEventListener("pageshow", listener);
  };
}
