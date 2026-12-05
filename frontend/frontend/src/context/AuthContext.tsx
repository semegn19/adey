"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { useRouter } from "next/navigation";
import { apiClient, ApiError } from "../lib/api-client";
import { isGuestAllowedPath } from "../lib/access-policy";
import {
  clearCoverCookie,
  isSafeDashboardPath,
  saveUnlockTarget,
  setCoverCookie,
} from "../lib/camouflage";
import type {
  AuthSession,
  AuthUser,
  SignInRequest,
  SignUpRequest,
} from "../types/auth";

type AuthStatus = "loading" | "authenticated" | "unauthenticated" | "error";
type AccountMode = "personal" | "institution";

interface AuthContextValue {
  user: AuthUser | null;
  session: AuthSession | null;
  status: AuthStatus;
  error: string | null;
  login(input: SignInRequest, options?: { accountMode?: AccountMode }): Promise<void>;
  register(input: SignUpRequest, options?: { redirectTo?: string | false }): Promise<void>;
  startGuest(): Promise<void>;
  logout(): Promise<void>;
  quickLock(): Promise<void>;
  refresh(): Promise<void>;
}
const AuthContext = createContext<AuthContextValue | undefined>(undefined);

function safeNextDashboardPath(fallback = "/dashboard"): string {
  if (typeof window === "undefined") return fallback;
  const next = new URLSearchParams(window.location.search).get("next");
  return isSafeDashboardPath(next) ? next : fallback;
}

/** React holds only the public user/session expiry; JavaScript never reads JWTs. */
export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<AuthSession | null>(null);
  const [status, setStatus] = useState<AuthStatus>("loading");
  const [error, setError] = useState<string | null>(null);
  const router = useRouter();
  const generation = useRef(0);
  const active = useRef<AbortController | null>(null);
  const mutation = useRef(false);
  const guestBootstrap = useRef(false);
  const channel = useRef<BroadcastChannel | null>(null);

  const apply = useCallback(
    (value: AuthSession | null) => {
      const current = value && value.expiresAt > Date.now() ? value : null;
      setSession(current);
      setStatus(current ? "authenticated" : "unauthenticated");
      setError(null);
      if (typeof window === "undefined") return;
      const pathname = window.location.pathname;
      const onDashboard = /^\/dashboard(?:\/|$)/u.test(pathname);
      if (!current && onDashboard) {
        if (isGuestAllowedPath(pathname)) {
          if (!guestBootstrap.current && !mutation.current) {
            guestBootstrap.current = true;
            setStatus("loading");
            void apiClient.auth
              .startGuest()
              .then((guestSession) => {
                setSession(guestSession);
                setStatus("authenticated");
                setError(null);
              })
              .catch(() => {
                setStatus("unauthenticated");
              })
              .finally(() => {
                guestBootstrap.current = false;
              });
          }
        } else {
          router.replace("/signin");
        }
      } else if (current?.user.isGuest && onDashboard && !isGuestAllowedPath(pathname)) {
        router.replace("/signin");
      }
    },
    [router],
  );

  const refresh = useCallback(async () => {
    if (mutation.current) return;
    const epoch = ++generation.current;
    active.current?.abort();
    const controller = new AbortController();
    active.current = controller;
    try {
      const result = await apiClient.auth.getSession({
        signal: controller.signal,
      });
      if (epoch === generation.current) apply(result);
    } catch (failure) {
      if (epoch !== generation.current) return;
      setSession(null);
      setStatus("error");
      setError(failure instanceof ApiError ? failure.code : "unavailable");
    }
  }, [apply]);

  const changeSession = useCallback(
    async (
      operation: "login" | "register" | "logout" | "quickLock" | "guest",
      input?: SignInRequest | SignUpRequest,
      options?: { accountMode?: AccountMode; redirectTo?: string | false },
    ) => {
      if (mutation.current) throw new ApiError("auth_operation_in_progress");
      mutation.current = true;
      const epoch = ++generation.current;
      active.current?.abort();
      active.current = null;
      setStatus("loading");
      setError(null);
      try {
        // Serialize mutations; cancelling a browser request cannot undo server cookies.
        const result =
          operation === "logout"
            ? (await apiClient.auth.signOut(), null)
            : operation === "quickLock"
              ? (await apiClient.auth.quickLock(), null)
              : operation === "guest"
                ? await apiClient.auth.startGuest()
                : operation === "register"
                  ? await apiClient.auth.signUp(input as SignUpRequest)
                  : await apiClient.auth.signIn(input as SignInRequest);
        if (epoch !== generation.current) return;
        apply(result);
        channel.current?.postMessage("session-changed");
        if (operation === "quickLock") {
          setCoverCookie();
          saveUnlockTarget(null);
          router.replace("/calendar");
        } else if (operation === "logout") {
          clearCoverCookie();
          saveUnlockTarget(null);
          router.replace("/signin");
        } else if (operation === "login") {
          const userRoles = result?.user.roles ?? [];
          const isProOnly =
            userRoles.includes("verified_professional") &&
            !userRoles.includes("verified_organization");
          const isPolicyOnly =
            userRoles.includes("policymaker") &&
            !userRoles.includes("verified_organization") &&
            !userRoles.includes("verified_professional");
          const fallback =
            options?.accountMode === "institution"
              ? "/dashboard/partner"
              : isProOnly
                ? "/dashboard/professional"
                : isPolicyOnly
                  ? "/dashboard/insights"
                  : "/dashboard";
          saveUnlockTarget(safeNextDashboardPath(fallback));
          setCoverCookie();
          router.replace("/calendar");
        } else if (operation === "register" && options?.redirectTo !== false) {
          router.replace(
            typeof options?.redirectTo === "string"
              ? options.redirectTo
              : safeNextDashboardPath(),
          );
        }
        router.refresh();
      } catch (failure) {
        if (epoch === generation.current) {
          setSession(null);
          setStatus("error");
          setError(failure instanceof ApiError ? failure.code : "unavailable");
        }
        throw failure;
      } finally {
        mutation.current = false;
      }
    },
    [apply, router],
  );

  const invalidateSessionFetch = useCallback(() => {
    generation.current++;
    active.current?.abort();
  }, []);

  useEffect(() => {
    let stopped = false;
    queueMicrotask(() => {
      if (!stopped) void refresh();
    });
    const focus = () => {
      void refresh();
    };
    const visible = () => {
      if (document.visibilityState === "visible") void refresh();
    };
    window.addEventListener("focus", focus);
    document.addEventListener("visibilitychange", visible);
    if (typeof BroadcastChannel !== "undefined") {
      channel.current = new BroadcastChannel("adey-auth");
      channel.current.onmessage = (event) => {
        if (event.data === "session-changed") void refresh();
      };
    }
    return () => {
      stopped = true;
      invalidateSessionFetch();
      channel.current?.close();
      channel.current = null;
      window.removeEventListener("focus", focus);
      document.removeEventListener("visibilitychange", visible);
    };
  }, [refresh, invalidateSessionFetch]);

  useEffect(() => {
    if (!session) return;
    const timeout = setTimeout(
      () => apply(null),
      Math.min(Math.max(0, session.expiresAt - Date.now()), 2_147_483_647),
    );
    return () => clearTimeout(timeout);
  }, [session, apply]);

  return (
    <AuthContext.Provider
      value={{
        user: session?.user ?? null,
        session,
        status,
        error,
        refresh,
        login: (input, options) => changeSession("login", input, options),
        register: (input, options) => changeSession("register", input, options),
        startGuest: () => changeSession("guest"),
        logout: () => changeSession("logout"),
        quickLock: () => changeSession("quickLock"),
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be called inside AuthProvider.");
  return context;
}
