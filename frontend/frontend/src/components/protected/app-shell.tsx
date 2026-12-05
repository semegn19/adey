"use client";
import { useUiTranslation } from "@/context/LocaleContext";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { apiClient } from "@/lib/api-client";
import {
  checkMicrophoneReady,
  DEFAULT_DURESS_PHRASE,
  DEFAULT_SOS_PHRASE,
  recognitionEventMatches,
  speechCtor,
  SPEECH_LOCALE_MAP,
  startWakeAudioSampler,
  verifyWakePhraseAudio,
  type MicStatus,
  type WakeAudioSampler,
} from "@/lib/voice-guard";
import { Brand } from "@/components/brand";
import { Button } from "@/components/ui/button";
import { Icon } from "@/components/ui/icon";
import { AdeyChatIcon } from "@/components/ui/adey-chat-icon";
import { Alert } from "@/components/ui/alert";
import { Skeleton } from "@/components/ui/skeleton";
import { useAuth } from "@/context/AuthContext";
import {
  FeatureProvider,
  useFeatures,
} from "@/components/features/feature-provider";
import { Act, Go, route } from "@/components/features/shared";
import { languageOf, type Language } from "@/lib/i18n";
import { languages } from "@/lib/prototype-content";
import { saveLanguagePreference } from "@/lib/language-preference";
import {
  hasCoverCookie,
  saveUnlockTarget,
  setCoverCookie,
} from "@/lib/camouflage";
const nav = [
  ["home", "home", "heart"],
  ["circles", "community", "people"],
  ["support", "support", "lock"],
  ["emergency", "emergency", "alert"],
  ["guidelines", "guidelines", "book"],
] as const;
function Shell({ children }: { children: ReactNode }) {
  const tr = useUiTranslation();
  const router = useRouter();
  const path = usePathname(),
    page = path.split("/")[2] || "home";
  const { data, error, loading, busy, refresh, act, t } = useFeatures();
  const { user, status, refresh: refreshAuth } = useAuth();
  const [covered, setCovered] = useState(false);
  const [concealed, setConcealed] = useState(false);
  const [savingLang, setSavingLang] = useState(false);
  const [langMenuOpen, setLangMenuOpen] = useState(false);
  const [institutionOwnerId, setInstitutionOwnerId] = useState<string | null>(null);
  const [micStatus, setMicStatus] = useState<MicStatus>("checking");
  const [voiceRetryKey, setVoiceRetryKey] = useState(0);
  const langMenuRef = useRef<HTMLDivElement>(null);
  const savedTitleRef = useRef<string | null>(null);
  const concealTitle = tr("My cycle");
  const concealTitleRef = useRef(concealTitle);
  const concealedRef = useRef(false);
  const redirectingCoverRef = useRef(false);
  const blurTimerRef = useRef<number | null>(null);
  const filePickerOpenRef = useRef(false);
  const voiceTriggerLockRef = useRef(false);
  const activeLanguage = languageOf(data?.language);
  const sosVoiceEnabled = data?.guards.sos.method === "voice";
  const duressVoiceEnabled = data?.guards.duress.method === "voice";
  const anyVoiceEnabled = Boolean(sosVoiceEnabled || duressVoiceEnabled);
  const onGuardPage = page === "emergency" || page === "duress";

  useEffect(() => {
    if (!anyVoiceEnabled || covered || concealed || onGuardPage) {
      return;
    }
    const Recognition = speechCtor();
    if (!Recognition) {
      setMicStatus("unsupported");
      return;
    }
    let cancelled = false;
    let recognition: {
      continuous: boolean;
      interimResults: boolean;
      maxAlternatives?: number;
      lang: string;
      onresult:
        | ((event: {
            resultIndex?: number;
            results: ArrayLike<ArrayLike<{ transcript: string }>>;
          }) => void)
        | null;
      onerror: ((event: { error?: string }) => void) | null;
      onend: (() => void) | null;
      start: () => void;
      stop: () => void;
      abort?: () => void;
    } | null = null;
    let restartTimer: number | null = null;
    let sampler: WakeAudioSampler | null = null;
    let pendingAudioCheck = false;
    let audioCheckInFlight = false;

    const stopRecognition = () => {
      if (restartTimer !== null) {
        window.clearTimeout(restartTimer);
        restartTimer = null;
      }
      sampler?.stop();
      sampler = null;
      if (recognition) {
        try {
          recognition.abort?.();
        } catch {}
        try {
          recognition.stop();
        } catch {}
        recognition = null;
      }
    };

    const startListening = async () => {
      setMicStatus("checking");
      const ready = await checkMicrophoneReady();
      if (cancelled) return;
      if (!ready) {
        setMicStatus("off");
        return;
      }
      setMicStatus("ready");
      const instance = new Recognition();
      recognition = instance;
      instance.continuous = true;
      instance.interimResults = true;
      instance.maxAlternatives = 5;
      instance.lang = SPEECH_LOCALE_MAP[activeLanguage];
      const sosPhrase = data?.guards.sos.phrase || DEFAULT_SOS_PHRASE;
      const duressPhrase = data?.guards.duress.phrase || DEFAULT_DURESS_PHRASE;

      const triggerMatchedAction = (matchedAction: "sos" | "duress") => {
        if (voiceTriggerLockRef.current) return;
        voiceTriggerLockRef.current = true;
        cancelled = true;
        stopRecognition();
        const notifyNearbyUsers =
          matchedAction === "sos"
            ? data?.guards.sos.nearby
            : data?.guards.duress.nearby;
        void (async () => {
          try {
            await apiClient.safety.trigger({
              action: matchedAction,
              triggerMethod: "voice",
              notifyNearbyUsers,
            });
            await refresh();
          } finally {
            router.push(
              matchedAction === "duress"
                ? "/dashboard/duress"
                : "/dashboard/emergency",
            );
            window.setTimeout(() => {
              voiceTriggerLockRef.current = false;
            }, 3000);
          }
        })();
      };

      void startWakeAudioSampler((blob) => {
        if (
          cancelled ||
          voiceTriggerLockRef.current ||
          !pendingAudioCheck ||
          audioCheckInFlight
        ) {
          return;
        }
        pendingAudioCheck = false;
        audioCheckInFlight = true;
        const primaryPhrase = sosVoiceEnabled ? sosPhrase : duressPhrase;
        void verifyWakePhraseAudio(blob, primaryPhrase, activeLanguage)
          .then((res) => {
            if (cancelled || voiceTriggerLockRef.current) return;
            if (res.matched) {
              triggerMatchedAction(sosVoiceEnabled ? "sos" : "duress");
            }
          })
          .finally(() => {
            audioCheckInFlight = false;
          });
      }).then((s) => {
        if (cancelled) {
          s?.stop();
        } else {
          sampler = s;
        }
      });

      instance.onresult = (event) => {
        if (voiceTriggerLockRef.current) return;
        const matchedAction: "sos" | "duress" | null =
          sosVoiceEnabled && recognitionEventMatches(event, sosPhrase).matched
            ? "sos"
            : duressVoiceEnabled &&
                recognitionEventMatches(event, duressPhrase).matched
              ? "duress"
              : null;
        if (matchedAction) {
          triggerMatchedAction(matchedAction);
        } else if (!audioCheckInFlight) {
          pendingAudioCheck = true;
          sampler?.flushNow();
        }
      };

      instance.onerror = (event) => {
        if (
          event?.error === "not-allowed" ||
          event?.error === "service-not-allowed" ||
          event?.error === "audio-capture"
        ) {
          cancelled = true;
          setMicStatus("off");
          stopRecognition();
        }
      };

      instance.onend = () => {
        if (cancelled || document.hidden) return;
        restartTimer = window.setTimeout(() => {
          if (cancelled || document.hidden || !recognition) return;
          try {
            recognition.start();
          } catch {}
        }, 250);
      };

      try {
        instance.start();
      } catch {
        setMicStatus("off");
      }
    };

    const handleStop = () => {
      cancelled = true;
      stopRecognition();
    };
    const handleVisibility = () => {
      if (document.hidden) {
        stopRecognition();
      } else if (!cancelled) {
        setVoiceRetryKey((k) => k + 1);
      }
    };

    window.addEventListener("adey:stop-device", handleStop);
    window.addEventListener("pagehide", handleStop);
    document.addEventListener("visibilitychange", handleVisibility);
    void startListening();

    return () => {
      cancelled = true;
      window.removeEventListener("adey:stop-device", handleStop);
      window.removeEventListener("pagehide", handleStop);
      document.removeEventListener("visibilitychange", handleVisibility);
      stopRecognition();
    };
  }, [
    anyVoiceEnabled,
    covered,
    concealed,
    onGuardPage,
    activeLanguage,
    sosVoiceEnabled,
    duressVoiceEnabled,
    data?.guards.sos.phrase,
    data?.guards.sos.nearby,
    data?.guards.duress.phrase,
    data?.guards.duress.nearby,
    voiceRetryKey,
    refresh,
    router,
  ]);
  const hasInstitution = Boolean(
    user &&
      !user.isGuest &&
      (institutionOwnerId === user.id || user.roles?.includes("verified_organization")),
  );
  const isProfessional = Boolean(
    user && !user.isGuest && user.roles?.includes("verified_professional"),
  );
  const isPolicymaker = Boolean(
    user && !user.isGuest && user.roles?.some((r) => ["policymaker", "admin"].includes(r)),
  );

  useEffect(() => {
    if (!user || user.isGuest) return;
    const controller = new AbortController();
    apiClient.institutions
      .myOrganizations({ signal: controller.signal })
      .then((res) => {
        if (!controller.signal.aborted && res.institutions.length > 0) {
          setInstitutionOwnerId(user.id);
        }
      })
      .catch(() => {});
    return () => controller.abort();
  }, [user]);

  useEffect(() => {
    if (!langMenuOpen) return;
    const onPointerDown = (e: MouseEvent) => {
      if (langMenuRef.current && !langMenuRef.current.contains(e.target as Node)) {
        setLangMenuOpen(false);
      }
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setLangMenuOpen(false);
    };
    document.addEventListener("mousedown", onPointerDown);
    window.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onPointerDown);
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [langMenuOpen]);

  async function handleLanguageSelect(nextCode: string) {
    const code: Language = languageOf(nextCode);
    saveLanguagePreference(code);
    setLangMenuOpen(false);
    setSavingLang(true);
    try {
      await apiClient.preferences.update({ language: code }).catch(() => {});
      await act({ type: "language", value: code });
      if (!user?.isGuest) {
        await refreshAuth().catch(() => {});
      }
    } finally {
      setSavingLang(false);
    }
  }
  useEffect(() => {
    concealTitleRef.current = concealTitle;
  }, [concealTitle]);

  useEffect(() => {
    const stop = () => window.dispatchEvent(new Event("adey:stop-device"));
    const clearBlurTimer = () => {
      if (blurTimerRef.current !== null) {
        window.clearTimeout(blurTimerRef.current);
        blurTimerRef.current = null;
      }
    };
    const engageCamouflage = () => {
      clearBlurTimer();
      stop();
      if (savedTitleRef.current === null) {
        savedTitleRef.current = document.title;
      }
      document.title = concealTitleRef.current;
      concealedRef.current = true;
      setConcealed(true);
      setCoverCookie();
      saveUnlockTarget(null);
      if (!redirectingCoverRef.current && location.pathname !== "/calendar") {
        redirectingCoverRef.current = true;
        location.replace("/calendar");
      }
    };

    if (hasCoverCookie()) {
      engageCamouflage();
      return;
    }

    const onVisibility = () => {
      if (document.hidden || concealedRef.current || hasCoverCookie()) {
        engageCamouflage();
      }
    };
    const onPageHide = () => {
      engageCamouflage();
    };
    const onPageShow = (event: PageTransitionEvent) => {
      if (event.persisted || concealedRef.current || hasCoverCookie()) {
        engageCamouflage();
      }
    };
    const onDocumentClick = (event: MouseEvent) => {
      const target = event.target;
      const isFileInput =
        target instanceof HTMLInputElement && target.type === "file";
      const isFileLabel =
        target instanceof HTMLLabelElement &&
        target.control instanceof HTMLInputElement &&
        target.control.type === "file";
      if (isFileInput || isFileLabel) {
        filePickerOpenRef.current = true;
      }
    };
    const onBlur = () => {
      if (filePickerOpenRef.current) return;
      if (document.hidden) {
        engageCamouflage();
        return;
      }
      if (blurTimerRef.current !== null) return;
      blurTimerRef.current = window.setTimeout(() => {
        blurTimerRef.current = null;
        engageCamouflage();
      }, 150);
    };
    const onFocus = () => {
      filePickerOpenRef.current = false;
      clearBlurTimer();
      if (concealedRef.current || hasCoverCookie()) {
        engageCamouflage();
      }
    };

    window.addEventListener("pagehide", onPageHide);
    window.addEventListener("pageshow", onPageShow);
    window.addEventListener("blur", onBlur);
    window.addEventListener("focus", onFocus);
    document.addEventListener("visibilitychange", onVisibility);
    document.addEventListener("click", onDocumentClick, true);
    return () => {
      clearBlurTimer();
      window.removeEventListener("pagehide", onPageHide);
      window.removeEventListener("pageshow", onPageShow);
      window.removeEventListener("blur", onBlur);
      window.removeEventListener("focus", onFocus);
      document.removeEventListener("visibilitychange", onVisibility);
      document.removeEventListener("click", onDocumentClick, true);
      if (!redirectingCoverRef.current && savedTitleRef.current !== null) {
        document.title = savedTitleRef.current;
        savedTitleRef.current = null;
      }
      stop();
    };
  }, []);
  useEffect(() => {
    document.documentElement.lang = data?.language || "en";
    return () => {
      document.documentElement.lang = "en";
    };
  }, [data?.language]);
  useEffect(() => {
    document.getElementById("feature-main")?.focus({ preventScroll: true });
  }, [path]);
  function cover() {
    setCovered(true);
    concealedRef.current = true;
    redirectingCoverRef.current = true;
    document.title = tr("My cycle");
    window.dispatchEvent(new Event("adey:stop-device"));
    setCoverCookie();
    saveUnlockTarget(null);
    void act({ type: "stopSharing" });
    void apiClient.community.mutate({ type: "stopSharing" }).catch(() => {});
    void fetch("/api/auth/quick-lock", {
      method: "POST",
      credentials: "same-origin",
      keepalive: true,
    }).catch(() => {});
    location.replace("/calendar");
  }
  if (covered || concealed) {
    return (
      <div className="neutral-cover" aria-hidden="true">
        <div className="period-cover">
          <header>
            <span aria-hidden="true">❀</span>
            <p>{tr("My cycle")}</p>
          </header>
        </div>
      </div>
    );
  }
  const active = [
    "circle",
    "new-post",
    "new-circle",
    "posts",
    "messages",
    "conversation",
    "gatherings",
  ].includes(page)
    ? "circles"
    : ["family", "buddy", "report", "consultation"].includes(page)
      ? "support"
      : ["duress", "helplines", "incidents"].includes(page)
        ? "emergency"
        : ["guide", "reading", "saved", "assessment"].includes(page)
          ? "guidelines"
          : page;
  return (
    <div className="workspace">
      <aside className="workspace-sidebar">
        <Brand label={tr("Adey home")} />
        <p>{tr("Rooted in sisterhood")}</p>
        <nav aria-label={tr("Main navigation")}>
          {nav.map(([key, label, icon]) => (
            <Link
              key={key}
              href={route(key)}
              aria-current={active === key ? "page" : undefined}
            >
              <Icon name={icon} />
              {t(label)}
            </Link>
          ))}
          {hasInstitution && (
            <Link
              href={route("partner")}
              aria-current={page === "partner" ? "page" : undefined}
            >
              <Icon name="shield" />
              {tr("Partner portal")}
            </Link>
          )}
          {isProfessional && (
            <Link
              href={route("professional")}
              aria-current={page === "professional" ? "page" : undefined}
            >
              <Icon name="people" />
              {tr("Professional portal")}
            </Link>
          )}
          {isPolicymaker && (
            <Link
              href={route("insights")}
              aria-current={page === "insights" ? "page" : undefined}
            >
              <Icon name="pulse" />
              {tr("Insights portal")}
            </Link>
          )}
        </nav>
        <span className="sidebar-flower" aria-hidden="true">
          ✳
        </span>
      </aside>
      <div className="workspace-body">
        <header className="workspace-header">
          <Link className="workspace-wordmark" href="/dashboard">
            adey<span>.</span>
          </Link>
          {user?.isGuest && (
            <span className="workspace-demo">{tr("Guest mode")}</span>
          )}
          <div className="header-controls">
            {anyVoiceEnabled && !onGuardPage && (micStatus === "ready" || micStatus === "off" || micStatus === "unsupported") && (
              <button
                type="button"
                className="workspace-demo"
                onClick={() => setVoiceRetryKey((k) => k + 1)}
                title={
                  micStatus === "ready"
                    ? tr("Microphone is ON — listening for")
                    : tr("Microphone is off or permission was denied. Turn on your microphone to use voice activation.")
                }
              >
                {micStatus === "ready" ? tr("Mic ON") : tr("Mic OFF")}
              </button>
            )}
            <div className="header-lang-menu" ref={langMenuRef}>
              <button
                type="button"
                className="header-lang-btn"
                aria-label={t("languages")}
                aria-haspopup="listbox"
                aria-expanded={langMenuOpen}
                disabled={savingLang}
                onClick={() => setLangMenuOpen((open) => !open)}
              >
                <span>{activeLanguage.toUpperCase()}</span>
                <span aria-hidden="true">▾</span>
              </button>
              {langMenuOpen && (
                <div
                  className="header-lang-dropdown"
                  role="listbox"
                  aria-label={t("languages")}
                >
                  {languages.map((lang) => {
                    const selected = activeLanguage === lang.code;
                    return (
                      <button
                        key={lang.code}
                        type="button"
                        role="option"
                        aria-selected={selected}
                        className={`header-lang-option ${selected ? "selected" : ""}`}
                        onClick={() => void handleLanguageSelect(lang.code)}
                      >
                        <span className="header-lang-code">{lang.code.toUpperCase()}</span>
                        <span>{lang.name}</span>
                      </button>
                    );
                  })}
                </div>
              )}
            </div>
            {user?.isGuest ? (
              <Link className="button button-secondary header-space-btn" href="/signin">
                {tr("Sign in")}
              </Link>
            ) : (
              <>
                {hasInstitution && (
                  <Link
                    className="button button-secondary header-space-btn"
                    href={route("partner")}
                    aria-current={page === "partner" ? "page" : undefined}
                  >
                    <Icon name="shield" />
                    {tr("Partner portal")}
                  </Link>
                )}
                {isProfessional && (
                  <Link
                    className="button button-secondary header-space-btn"
                    href={route("professional")}
                    aria-current={page === "professional" ? "page" : undefined}
                  >
                    <Icon name="people" />
                    {tr("Professional portal")}
                  </Link>
                )}
                {isPolicymaker && (
                  <Link
                    className="button button-secondary header-space-btn"
                    href={route("insights")}
                    aria-current={page === "insights" ? "page" : undefined}
                  >
                    <Icon name="pulse" />
                    {tr("Insights portal")}
                  </Link>
                )}
                <Link
                  className="button button-secondary header-space-btn"
                  href={route("space")}
                  aria-current={page === "space" ? "page" : undefined}
                >
                  <Icon name="people" />
                  {t("space")}
                </Link>
              </>
            )}
            <button
              className="quick-exit"
              onClick={cover}
              aria-label={tr("Quick exit to period tracker")}
              title={tr("Quick exit")}
            >
              <Icon name="back" />
            </button>
          </div>
        </header>
        <main id="main-content">
          <div id="feature-main" className="workspace-main" tabIndex={-1}>
            {(!user && status === "loading") || (user && !data && loading) ? (
              <Skeleton label={tr("Loading your space…")} />
            ) : !user ? (
              <Alert>
                {status === "error"
                  ? tr("Your session could not be checked.")
                  : tr("Your session has ended.")}{" "}
                <Link href="/signin">{tr("Sign in")}</Link>
              </Alert>
            ) : (
              <>
                {error &&
                  !(
                    data &&
                    !data.consent &&
                    error === "Start the demo workspace before saving changes."
                  ) && (
                    <Alert>
                      <span>{tr(error)}</span>
                      <Button
                        variant="quiet"
                        disabled={busy}
                        onClick={() => void refresh()}
                      >
                        {tr("Reload workspace")}
                      </Button>
                    </Alert>
                  )}
                {!data ? (
                  <Button onClick={() => void refresh()}>
                    {tr("Try again")}
                  </Button>
                ) : (
                  <>
                    {!data.consent && !covered && !concealed && (
                      <div
                        role="dialog"
                        aria-modal="true"
                        aria-labelledby="workspace-consent-title"
                        style={{
                          position: "fixed",
                          inset: 0,
                          zIndex: 60,
                          background: "rgba(20, 12, 18, 0.45)",
                          display: "flex",
                          alignItems: "center",
                          justifyContent: "center",
                          padding: "1.25rem",
                        }}
                      >
                        <div
                          className="card stack"
                          style={{ maxWidth: 480, width: "100%" }}
                        >
                          <h2 id="workspace-consent-title">
                            {tr("Workspace consent required")}
                          </h2>
                          <p>
                            {tr(
                              "Before saving safety settings, preferences, or private notes in this workspace, please confirm your consent to store workspace data for your session.",
                            )}
                          </p>
                          {error && (
                            <Alert>
                              <span>{tr(error)}</span>
                            </Alert>
                          )}
                          <Button
                            loading={busy}
                            onClick={() =>
                              void act({ type: "consent", enabled: true })
                            }
                          >
                            {tr("I agree & continue")}
                          </Button>
                        </div>
                      </div>
                    )}
                    {data.emergency.mode !== "idle" && (
                      <div className="activity-strip">
                        <Go
                          page={
                            data.emergency.mode === "sos"
                              ? "emergency"
                              : "duress"
                          }
                        >
                          {data.emergency.mode === "sos"
                            ? "SOS"
                            : t("duressTab")}{" "}
                          {tr("practice active · no alerts sent")}
                        </Go>
                        <Act command={{ type: "emergency", action: "stop" }}>
                          {tr("End practice")}
                        </Act>
                      </div>
                    )}
                    {(data.buddy.phase === "active" ||
                      data.family.some((m) => m.status === "sharing")) && (
                      <div className="activity-strip">
                        <span>{tr("Simulated sharing active")}</span>
                        <Act command={{ type: "stopSharing" }}>
                          {tr("Stop all sharing")}
                        </Act>
                      </div>
                    )}
                    {children}
                  </>
                )}
              </>
            )}
          </div>
        </main>
      </div>
      <nav className="workspace-bottom" aria-label={tr("Main navigation")}>
        {nav.map(([key, label, icon]) => (
          <Link
            key={key}
            href={route(key)}
            aria-current={active === key ? "page" : undefined}
            className={key === "emergency" ? "emergency-nav" : ""}
          >
            <Icon name={icon} />
            <span>{t(label)}</span>
          </Link>
        ))}
      </nav>
      {![
        "ask",
        "emergency",
        "duress",
        "helplines",
        "incidents",
        "conversation",
        "report",
        "partner",
      ].includes(page) && (
        <Link
          href={route("ask")}
          className="assistant-bubble"
          aria-label={t("ask")}
          title={t("ask")}
        >
          <AdeyChatIcon />
        </Link>
      )}
    </div>
  );
}
export function ProtectedApp({ children }: { children: ReactNode }) {
  return (
    <FeatureProvider>
      <Shell>{children}</Shell>
    </FeatureProvider>
  );
}
