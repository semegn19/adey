export interface ApiEnvironment {
  apiBaseUrl: string;
  apiTimeoutMs: number;
}

/** Accept an API path or HTTP(S) origin with a path, without embedded secrets. */
export function validateApiBaseUrl(value: string): string {
  const input = value.trim();
  if (!input || /[\s\\?#%]/u.test(input) || input.includes("//") && input.startsWith("/")) {
    throw new Error("API base URL must be a path or HTTP(S) URL without a query or fragment.");
  }
  const relative = input.startsWith("/");
  if (!relative && !/^https?:\/\//u.test(input)) {
    throw new Error("API base URL must start with /, https://, or http://.");
  }
  const url = new URL(input, "https://adey.invalid");
  if (url.username || url.password || input.split("/").some((part) => part === "." || part === "..")) {
    throw new Error("API base URL cannot contain credentials or relative path segments.");
  }
  const loopback = ["localhost", "127.0.0.1", "[::1]"].includes(url.hostname);
  if (url.protocol === "http:" && !loopback) {
    throw new Error("HTTP is allowed only for a local development server; use HTTPS otherwise.");
  }
  return relative ? url.pathname.replace(/\/+$/u, "") || "/" : url.href.replace(/\/+$/u, "");
}

export function validateApiTimeout(value: number): number {
  if (!Number.isInteger(value) || value < 1 || value > 120_000) {
    throw new Error("API timeout must be an integer between 1 and 120000 milliseconds.");
  }
  return value;
}

// Direct property references are required for Next.js public build-time values.
export const env: Readonly<ApiEnvironment> = Object.freeze({
  apiBaseUrl: validateApiBaseUrl(process.env.NEXT_PUBLIC_API_BASE_URL ?? "/api"),
  apiTimeoutMs: validateApiTimeout(Number(process.env.NEXT_PUBLIC_API_TIMEOUT_MS ?? "15000")),
});
