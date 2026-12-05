export type BackendReadiness = "idle" | "checking" | "waking" | "ready" | "unavailable";

export class BackendReadinessError extends Error {
  constructor(public readonly code: "backend_unavailable" | "aborted") {
    super(code);
  }
}

/** One health-check loop per browser tab; never retries an application mutation. */
export function createBackendReadiness(options: {
  fetch?: typeof fetch;
  now?: () => number;
  waitMs?: number;
  probeMs?: number;
  retryMs?: number;
  noticeMs?: number;
  freshMs?: number;
} = {}) {
  const fetcher = options.fetch ?? ((...args: Parameters<typeof fetch>) => fetch(...args));
  const now = options.now ?? Date.now;
  const waitMs = options.waitMs ?? 120_000;
  const probeMs = options.probeMs ?? 12_000;
  const retryMs = options.retryMs ?? 2_000;
  const listeners = new Set<() => void>();
  let state: BackendReadiness = "idle";
  let readyUntil = 0;
  let pending: Promise<void> | undefined;

  function publish(next: BackendReadiness) {
    state = next;
    for (const listener of listeners) listener();
  }

  async function probe(timeoutMs: number): Promise<boolean> {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    try {
      const response = await fetcher("/api/backend-status", {
        method: "GET",
        credentials: "omit",
        cache: "no-store",
        redirect: "error",
        signal: controller.signal,
      });
      if (!response.ok) return false;
      const body: unknown = await response.json();
      return !!body && typeof body === "object" && "ready" in body && body.ready === true;
    } catch {
      return false;
    } finally {
      clearTimeout(timer);
    }
  }

  async function connect() {
    const deadline = now() + waitMs;
    publish("checking");
    const notice = setTimeout(() => publish("waking"), options.noticeMs ?? 1_500);
    try {
      while (now() < deadline) {
        if (await probe(Math.min(probeMs, deadline - now()))) {
          readyUntil = now() + (options.freshMs ?? 60_000);
          publish("ready");
          return;
        }
        const remaining = deadline - now();
        if (remaining > 0) await new Promise((resolve) => setTimeout(resolve, Math.min(retryMs, remaining)));
      }
      publish("unavailable");
      throw new BackendReadinessError("backend_unavailable");
    } finally {
      clearTimeout(notice);
    }
  }

  function ensure(signal?: AbortSignal): Promise<void> {
    if (signal?.aborted) return Promise.reject(new BackendReadinessError("aborted"));
    if (now() < readyUntil) return Promise.resolve();
    if (!pending) {
      pending = connect().finally(() => { pending = undefined; });
    }
    const shared = pending;
    if (!signal) return shared;
    // Cancelling one component must not cancel the other callers waiting for startup.
    return new Promise((resolve, reject) => {
      const abort = () => reject(new BackendReadinessError("aborted"));
      signal.addEventListener("abort", abort, { once: true });
      shared.then(resolve, reject).finally(() => signal.removeEventListener("abort", abort));
    });
  }

  return {
    ensure,
    invalidate: () => { readyUntil = 0; },
    getSnapshot: () => state,
    subscribe: (listener: () => void) => {
      listeners.add(listener);
      return () => { listeners.delete(listener); };
    },
  };
}

export const backendReadiness = createBackendReadiness();
