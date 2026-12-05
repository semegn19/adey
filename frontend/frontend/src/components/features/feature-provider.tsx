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
import { apiClient, ApiError } from "@/lib/api-client";
import {
  commandSchema,
  type FeatureState,
  type FeatureCommand,
} from "@/types/features";
import { prototypeText, languageOf } from "@/lib/i18n";
import { LocaleProvider } from "@/context/LocaleContext";
import { useAuth } from "@/context/AuthContext";
export function featureError(error: unknown): string {
  const code = error instanceof ApiError ? error.code : "unavailable";
  const messages: Record<string, string> = {
    consent_required: "Start the demo workspace before saving changes.",
    changed: "This workspace changed in another tab. Reload it and try again.",
    join_circle_first: "Join this circle before posting or replying.",
    verification_required: "Complete the demo verification step first.",
    sharing_consent_required:
      "Allow simulated sharing in My Space → Permissions first.",
    storage_consent_required:
      "Allow demo diary storage in My Space → Permissions first.",
    different_destinations_required:
      "Choose different start and destination places.",
    invalid_transition:
      "This action is no longer available. Refresh to see the latest status.",
    invalid_request: "Check your details and try again.",
    conversation_exists:
      "A conversation with this person already exists. Open it from Private conversations.",
    date_in_past: "Choose a future date and time.",
    demo_limit_reached:
      "This demo workspace is full. Remove old entries or reset it in My Space.",
    sign_in_required: "Your session has ended. Sign in again to continue.",
    try_later: "Too many requests. Please wait before trying again.",
    not_found: "This item was not found or has expired.",
    invalid_recovery_code: "Enter the complete 64-character recovery code.",
    reviewer_required: "Enter a valid reviewer code from the support server.",
    code_required: "A recovery or reviewer code is required.",
    consent_required_support: "Choose consent before continuing.",
  };
  return (
    messages[code] ??
    "We couldn’t complete that request. Check your connection and try again. Your changes have not been confirmed."
  );
}
type Value = {
  data: FeatureState | null;
  loading: boolean;
  busy: boolean;
  error: string | null;
  refresh: () => Promise<void>;
  act: (command: FeatureCommand) => Promise<boolean>;
  t: (key: string) => string;
  clearError: () => void;
  recoveryCode: string;
  setRecoveryCode: (code: string) => void;
  askDraft: string;
  setAskDraft: (draft: string) => void;
};
const Context = createContext<Value | null>(null);
export function FeatureProvider({ children }: { children: ReactNode }) {
  const { user, refresh: refreshAuth } = useAuth();
  const userId = user?.id;
  const preferredLang = user?.preferredLang;
  const [recoveryCode, setRecoveryCode] = useState("");
  const [askDraft, setAskDraft] = useState("");
  const [owner, setOwner] = useState<string | undefined>(undefined);
  const [data, setData] = useState<FeatureState | null>(null),
    [loading, setLoading] = useState(true),
    [busy, setBusy] = useState(false),
    [error, setError] = useState<string | null>(null);
  const current = useRef<FeatureState | null>(null),
    epoch = useRef(0),
    active = useRef<AbortController | null>(null),
    working = useRef(false);
  const assign = useCallback(
    (next: FeatureState) => {
      current.current = next;
      setData(next);
      setOwner(userId);
      document.cookie = `adey_language=${next.language}; Path=/; SameSite=Lax; Max-Age=31536000${location.protocol === "https:" ? "; Secure" : ""}`;
      window.dispatchEvent(new Event("adey:language"));
    },
    [userId],
  );
  const refresh = useCallback(async () => {
    if (working.current) return;
    const generation = ++epoch.current;
    active.current?.abort();
    const controller = new AbortController();
    active.current = controller;
    setLoading(true);
    setError(null);
    try {
      const fetched = await apiClient.features.get({ signal: controller.signal });
      const cookieLang =
        typeof document !== "undefined"
          ? document.cookie
              .split("; ")
              .find((c) => c.startsWith("adey_language="))
              ?.split("=")[1]
          : undefined;
      const effectivePreferred = preferredLang
        ? languageOf(preferredLang)
        : cookieLang
          ? languageOf(cookieLang)
          : undefined;
      const next =
        effectivePreferred &&
        (fetched.version === 0 ||
          (preferredLang && fetched.language !== effectivePreferred))
          ? { ...fetched, language: effectivePreferred }
          : fetched;
      if (generation === epoch.current) assign(next);
    } catch (e) {
      if (generation === epoch.current) {
        setError(featureError(e));
        if (e instanceof ApiError && e.status === 401) {
          current.current = null;
          setData(null);
          void refreshAuth();
        }
      }
    } finally {
      if (generation === epoch.current) setLoading(false);
    }
  }, [assign, preferredLang, refreshAuth]);
  const act = useCallback(
    async (command: FeatureCommand) => {
      if (working.current) return false;
      const validated = commandSchema.safeParse(command);
      if (!validated.success) {
        setError("Check the form fields and try again.");
        return false;
      }
      const snapshot = current.current;
      if (!snapshot) return false;
      const generation = ++epoch.current;
      active.current?.abort();
      const controller = new AbortController();
      active.current = controller;
      working.current = true;
      setBusy(true);
      setError(null);
      try {
        const next = await apiClient.features.mutate(
          validated.data,
          snapshot.version,
          crypto.randomUUID(),
          { signal: controller.signal },
        );
        if (generation !== epoch.current) return false;
        assign(next);
        return true;
      } catch (e) {
        if (generation === epoch.current) {
          setError(featureError(e));
          if (e instanceof ApiError && e.status === 401) {
            current.current = null;
            setData(null);
            void refreshAuth();
          }
        }
        return false;
      } finally {
        working.current = false;
        if (generation === epoch.current) {
          setBusy(false);
          setLoading(false);
        }
      }
    },
    [assign, refreshAuth],
  );
  const invalidate = useCallback(() => {
    epoch.current++;
    active.current?.abort();
    current.current = null;
  }, []);
  useEffect(() => {
    let stopped = false;
    // Defer the initial fetch so strict-mode cleanup can cancel a discarded mount.
    queueMicrotask(() => {
      if (!stopped && userId) {
        setRecoveryCode("");
        setAskDraft("");
        void refresh();
      }
    });
    return () => {
      stopped = true;
      invalidate();
    };
  }, [userId, refresh, invalidate]);
  const emergencyStarted = data?.emergency.events[0]?.at;
  const emergencyMode = data?.emergency.mode;
  const retrySeconds = data?.guards.sos.interval ?? 30;
  useEffect(() => {
    if (emergencyMode !== "sos" || !emergencyStarted) return;
    const timer = setInterval(() => {
      if (document.hidden || working.current) return;
      void act({
        type: "emergency",
        action: Date.now() - emergencyStarted >= 900_000 ? "stop" : "retry",
      });
    }, retrySeconds * 1000);
    return () => clearInterval(timer);
  }, [emergencyMode, emergencyStarted, retrySeconds, act]);
  const language = data?.language || "en";
  const t = (key: string) => prototypeText(key, language);
  return (
    <LocaleProvider language={language}>
      <Context.Provider
        value={{
          data: owner === userId ? data : null,
          loading: loading || (!error && owner !== userId),
          busy,
          error,
          refresh,
          act,
          t,
          clearError: () => setError(null),
          recoveryCode: owner === userId ? recoveryCode : "",
          setRecoveryCode,
          askDraft: owner === userId ? askDraft : "",
          setAskDraft,
        }}
      >
        {children}
      </Context.Provider>
    </LocaleProvider>
  );
}
export function useFeatures() {
  const value = useContext(Context);
  if (!value) throw new Error("FeatureProvider is required");
  return value;
}
