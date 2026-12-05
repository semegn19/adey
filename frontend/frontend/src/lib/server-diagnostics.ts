import "server-only";

/** Log operational codes only: driver messages may contain SQL, tokens, or URLs. */
export function logServerFailure(
  scope: "storage_or_auth" | "backend_fetch",
  error: unknown,
) {
  const candidate =
    error && typeof error === "object"
      ? (error as {
          code?: unknown;
          cause?: { code?: unknown };
          name?: unknown;
          message?: unknown;
        })
      : {};
  const value = candidate.cause?.code ?? candidate.code;
  const timeout =
    candidate.name === "AbortError" ||
    (typeof candidate.message === "string" &&
      /timeout|timed out/i.test(candidate.message));
  const code =
    typeof value === "string" && /^[A-Z0-9_]{2,50}$/.test(value)
      ? value
      : timeout
        ? "CONNECTION_TIMEOUT"
        : "UNEXPECTED_ERROR";
  const kind = timeout ? "timeout" : "failure";
  console.error(`[adey:${scope}]`, { code, kind });
}

export function configurationError(code: string): Error {
  return Object.assign(
    new Error("Server configuration is incomplete or invalid."),
    { code },
  );
}
