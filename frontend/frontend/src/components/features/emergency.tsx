"use client";
import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { useLanguage, useUiTranslation } from "@/context/LocaleContext";
import { ApiError, apiClient } from "@/lib/api-client";
import { Card } from "@/components/ui/card";
import { Button, ButtonLink } from "@/components/ui/button";
import { Icon } from "@/components/ui/icon";
import { Alert } from "@/components/ui/alert";
import { Skeleton } from "@/components/ui/skeleton";
import { useAuth } from "@/context/AuthContext";
import { useFeatures } from "./feature-provider";
import {
  Empty,
  Field,
  Go,
  ListenButton,
  Notice,
  Tabs,
  Title,
  download,
  route,
  value,
} from "./shared";
import { LiveMap } from "../connected/live-map";
import { VERIFIED_HELPLINES, type HelplineCategory } from "@/lib/verified-helplines";
import type { DirectionsResponse } from "@/types/community";
import type { ConsentPurposeItem } from "@/types/phase2";
import type {
  DiaryEntryItem,
  IncomingTrustedAlertItem,
  LocationShareItem,
  NearbyAlertItem,
  NearbyPresenceItem,
  SafetyEventItem,
  TrustedContactItem,
} from "@/types/phase4";

function getFastBrowserCoords(timeoutMs = 2500): Promise<{ lat: number; lng: number } | null> {
  return new Promise((resolve) => {
    if (typeof navigator === "undefined" || !navigator.geolocation) {
      resolve(null);
      return;
    }
    let settled = false;
    const timer = setTimeout(() => {
      if (!settled) {
        settled = true;
        resolve(null);
      }
    }, timeoutMs);
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        if (!settled) {
          settled = true;
          clearTimeout(timer);
          resolve({ lat: pos.coords.latitude, lng: pos.coords.longitude });
        }
      },
      () => {
        if (!settled) {
          settled = true;
          clearTimeout(timer);
          resolve(null);
        }
      },
      { enableHighAccuracy: true, timeout: timeoutMs, maximumAge: 15_000 },
    );
  });
}

interface RecognitionLike {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  onresult: ((event: SpeechRecognitionEventLike) => void) | null;
  onerror: ((event?: { error?: string }) => void) | null;
  onend: (() => void) | null;
  start(): void;
  stop(): void;
  abort?: () => void;
}
interface SpeechRecognitionEventLike {
  resultIndex?: number;
  results: ArrayLike<ArrayLike<{ transcript: string }>>;
}
type SpeechRecognitionCtor = new () => RecognitionLike;

const SPEECH_LOCALE_MAP: Record<string, string> = {
  en: "en-US",
  am: "am-ET",
  so: "so-SO",
  om: "en-US",
  ti: "am-ET",
};

function normalizePhrase(input: string): string {
  return input.trim().toLowerCase().replace(/\s+/gu, " ");
}

function speechCtor(): SpeechRecognitionCtor | undefined {
  if (typeof window === "undefined") return undefined;
  const w = window as unknown as {
    SpeechRecognition?: SpeechRecognitionCtor;
    webkitSpeechRecognition?: SpeechRecognitionCtor;
  };
  return w.SpeechRecognition ?? w.webkitSpeechRecognition;
}

const DIARY_CATEGORIES = [
  "physical",
  "emotional",
  "sexual",
  "financial",
  "digital",
  "other",
] as const;

const HELPLINE_CATEGORY_LABELS: ReadonlyArray<readonly [HelplineCategory | "all", string]> = [
  ["all", "All lines"],
  ["gbv_legal", "GBV & Legal"],
  ["medical_ambulance", "Ambulance"],
  ["police", "Police"],
  ["mental_health", "Mental health & HIV"],
  ["srh", "Reproductive health"],
];

function HelplinesView() {
  const tr = useUiTranslation();
  const [category, setCategory] = useState<HelplineCategory | "all">("all");
  const [scopeFilter, setScopeFilter] = useState<"all" | "national" | "addis_ababa" | "toll_free">(
    "all",
  );
  const [query, setQuery] = useState("");

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return VERIFIED_HELPLINES.filter((item) => {
      if (category !== "all" && item.category !== category) return false;
      if (scopeFilter === "toll_free" && !item.tollFree) return false;
      if (
        scopeFilter === "national" &&
        item.coverage !== "national" &&
        item.coverage !== "outside_addis"
      ) {
        return false;
      }
      if (scopeFilter === "addis_ababa" && item.coverage !== "addis_ababa") return false;
      if (!q) return true;
      const hay = [
        item.name,
        item.operator,
        item.phone,
        item.description,
        item.coverageLabel,
        item.languages ?? "",
      ]
        .join(" ")
        .toLowerCase();
      return hay.includes(q);
    });
  }, [category, scopeFilter, query]);

  return (
    <div className="helplines-page">
      <Title
        title={tr("Verified emergency helplines")}
        description={tr(
          "Operational Ethiopian emergency, medical, police, legal aid, and trauma support lines verified from Adey’s audited directory.",
        )}
      />
      <Notice>
        {tr(
          "Only active lines confirmed by primary sources are listed here (inactive or unverified numbers such as legacy 6388 are excluded). Calling opens your phone dialer and may appear in phone call history.",
        )}
      </Notice>

      <div className="helplines-toolbar">
        <label className="field helplines-search">
          <span className="sr-only">{tr("Search helplines")}</span>
          <input
            type="search"
            className="input"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder={tr("Search by number, service, language, or agency…")}
          />
        </label>

        <div className="helplines-filter-row" role="group" aria-label={tr("Filter by support type")}>
          {HELPLINE_CATEGORY_LABELS.map(([key, label]) => (
            <button
              key={key}
              type="button"
              className={`circle-sort-chip ${category === key ? "active" : ""}`}
              aria-pressed={category === key}
              onClick={() => setCategory(key)}
            >
              {tr(label)}
            </button>
          ))}
        </div>

        <div className="helplines-filter-row" role="group" aria-label={tr("Filter by coverage or cost")}>
          {(
            [
              ["all", "All areas"],
              ["national", "National"],
              ["addis_ababa", "Addis Ababa"],
              ["toll_free", "Toll-free only"],
            ] as const
          ).map(([key, label]) => (
            <button
              key={key}
              type="button"
              className={`circle-sort-chip ${scopeFilter === key ? "active" : ""}`}
              aria-pressed={scopeFilter === key}
              onClick={() => setScopeFilter(key)}
            >
              {tr(label)}
            </button>
          ))}
        </div>
      </div>

      {filtered.length === 0 ? (
        <Empty>{tr("No verified helplines match those filters.")}</Empty>
      ) : (
        <div className="helplines-list">
          {filtered.map((item) => (
            <Card key={item.id} className="helpline-card">
              <div className="helpline-card-main">
                <div className="helpline-card-top">
                  <span className="helpline-number">{item.phone}</span>
                  <div className="helpline-tags">
                    <span className="helpline-tag">{tr(item.coverageLabel)}</span>
                    {item.tollFree && <span className="helpline-tag is-free">{tr("Toll-free")}</span>}
                    {item.hours && <span className="helpline-tag">{tr(item.hours)}</span>}
                  </div>
                </div>
                <h2>{tr(item.name)}</h2>
                <p className="helpline-operator">{tr(item.operator)}</p>
                <p className="helpline-desc">{tr(item.description)}</p>
                <div className="helpline-meta">
                  {item.languages && (
                    <span>
                      <strong>{tr("Languages")}:</strong> {tr(item.languages)}
                    </span>
                  )}
                  {item.altPhone && (
                    <span>
                      <strong>{tr("Alt")}:</strong> {item.altPhone}
                    </span>
                  )}
                </div>
              </div>
              <div className="helpline-card-actions">
                <a className="button button-primary helpline-call-btn" href={item.dialHref}>
                  <Icon name="phone" width="16" height="16" />
                  <span>
                    {tr("Call")} {item.phone}
                  </span>
                </a>
                <ListenButton
                  text={`${tr(item.name)}. ${item.phone}. ${tr(item.description)}`}
                />
              </div>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}

export function EmergencyFeature({ page }: { page: string }) {
  const tr = useUiTranslation();
  const language = useLanguage();
  const { user } = useAuth();
  const userIsGuest = user?.isGuest ?? false;
  const { data, t, act, busy: featureBusy } = useFeatures();
  const mode: "sos" | "duress" = page === "duress" ? "duress" : "sos";

  const [events, setEvents] = useState<SafetyEventItem[] | null>(null);
  const [consents, setConsents] = useState<ConsentPurposeItem[]>([]);
  const [contacts, setContacts] = useState<TrustedContactItem[]>([]);
  const [incomingAlerts, setIncomingAlerts] = useState<IncomingTrustedAlertItem[]>([]);
  const [incomingShares, setIncomingShares] = useState<LocationShareItem[]>([]);
  const [expandedAlertId, setExpandedAlertId] = useState<string | null>(null);
  const [alertRoute, setAlertRoute] = useState<DirectionsResponse | null>(null);
  const [alertRouteBusy, setAlertRouteBusy] = useState(false);
  const [alertViewerCoords, setAlertViewerCoords] = useState<{ lat: number; lng: number } | null>(null);
  const [nearbyEligible, setNearbyEligible] = useState(false);
  const [nearbyPresence, setNearbyPresence] = useState<NearbyPresenceItem | null>(null);
  const [nearbyAlerts, setNearbyAlerts] = useState<NearbyAlertItem[]>([]);
  const [showNearbyModal, setShowNearbyModal] = useState(false);
  const [revealedNearbyIds, setRevealedNearbyIds] = useState<string[]>([]);
  const notifiedNearbyRef = useRef<Set<string>>(new Set());

  const [loadError, setLoadError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [statusNotice, setStatusNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [setupBusy, setSetupBusy] = useState<string | null>(null);

  const [tapPrimed, setTapPrimed] = useState(false);
  const tapTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const [armedMode, setArmedMode] = useState<"sos" | "duress" | null>(null);
  const armed = armedMode === mode;
  const setArmed = useCallback(
    (next: boolean) => setArmedMode(next ? mode : null),
    [mode],
  );
  const [permissionNotice, setPermissionNotice] = useState(false);
  const [heard, setHeard] = useState("");
  const [micStatus, setMicStatus] = useState<MicStatus>("checking");
  const [speechLangOverride, setSpeechLangOverride] = useState<string | null>(null);
  const [editingPhrase, setEditingPhrase] = useState(false);
  const [phraseDraft, setPhraseDraft] = useState("");
  const [shakeCount, setShakeCount] = useState(0);
  const [motionSensorState, setMotionSensorState] = useState<
    "idle" | "checking" | "available" | "unavailable"
  >("idle");
  const [triggerNote, setTriggerNote] = useState("");
  const [duressCoverActive, setDuressCoverActive] = useState(false);
  const [coverUnlockError, setCoverUnlockError] = useState<string | null>(null);
  const [autoRecordEnabled, setAutoRecordEnabled] = useState(true);

  const [recState, setRecState] = useState<"idle" | "recording">("idle");
  const [recSeconds, setRecSeconds] = useState(0);

  const recorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const pendingUploadEventIdRef = useRef<string | null>(null);

  const guard = data?.guards[mode];
  const guardNearby = Boolean(guard?.nearby);
  const loading = events === null && !loadError;

  const activeSosEvent = useMemo(
    () =>
      (events ?? []).find(
        (ev) =>
          ev.event_type === "sos" &&
          !["cancelled", "resolved", "false_alarm"].includes(ev.status),
      ) ?? null,
    [events],
  );
  const activeDuressEvent = useMemo(
    () =>
      (events ?? []).find(
        (ev) =>
          ev.event_type === "duress" &&
          !["cancelled", "resolved", "false_alarm"].includes(ev.status),
      ) ?? null,
    [events],
  );
  const activeModeEvent = mode === "duress" ? activeDuressEvent : activeSosEvent;
  const activeModeEventRef = useRef<SafetyEventItem | null>(null);
  useEffect(() => {
    activeModeEventRef.current = activeModeEvent;
  }, [activeModeEvent]);

  const consentGranted = useCallback(
    (purpose: string) => Boolean(consents.find((c) => c.purpose === purpose)?.granted),
    [consents],
  );
  const audioPurpose = mode === "duress" ? "duress_audio_recording" : "sos_audio_recording";
  const hasAudioConsent = consentGranted(audioPurpose);
  const hasLocationConsent = consentGranted("live_location_sharing");
  const hasContactConsent = consentGranted("trusted_contact_sharing");
  const hasNearbyBroadcastConsent = consentGranted("nearby_sos_broadcast");
  const confirmedContacts = useMemo(
    () => contacts.filter((c) => c.status === "confirmed"),
    [contacts],
  );

  const stopTracks = useCallback(() => {
    streamRef.current?.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
  }, []);

  const uploadSafetyAudio = useCallback(
    async (eventId: string, blob: Blob) => {
      try {
        const res = await apiClient.safety.uploadAudio(eventId, blob, "safety.webm");
        setEvents((prev) =>
          (prev ?? []).map((item) => (item.id === eventId ? res.event : item)),
        );
        return true;
      } catch {
        return false;
      }
    },
    [],
  );

  const startRecorder = useCallback(async (): Promise<boolean> => {
    if (recorderRef.current?.state === "recording") return true;
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      return false;
    }
    try {
      const mic = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = mic;
      const rec = new MediaRecorder(mic);
      recorderRef.current = rec;
      const chunks: Blob[] = [];
      rec.ondataavailable = (e) => {
        if (e.data.size) chunks.push(e.data);
      };
      rec.onstop = () => {
        stopTracks();
        const nextBlob = new Blob(chunks, { type: rec.mimeType || "audio/webm" });
        const targetEventId =
          pendingUploadEventIdRef.current ?? activeModeEventRef.current?.id ?? null;
        setRecState("idle");
        setRecSeconds(0);
        if (targetEventId && nextBlob.size > 0) {
          void uploadSafetyAudio(targetEventId, nextBlob);
        }
      };
      rec.start();
      setRecSeconds(0);
      setRecState("recording");
      return true;
    } catch {
      setRecState("idle");
      return false;
    }
  }, [stopTracks, uploadSafetyAudio]);

  const stopRecorder = useCallback(async () => {
    const rec = recorderRef.current;
    if (!rec || rec.state !== "recording") return;
    await new Promise<void>((resolve) => {
      const origStop = rec.onstop;
      rec.onstop = (ev) => {
        if (origStop) origStop.call(rec, ev);
        resolve();
      };
      rec.stop();
    });
  }, []);

  const loadAll = useCallback(
    async (signal?: AbortSignal) => {
      if (userIsGuest) {
        setEvents([]);
        return;
      }
      try {
        const [evRes, consRes, contactsRes, incRes, locRes, nearRes] = await Promise.all([
          apiClient.safety.list({ signal }),
          apiClient.consents
            .list({ lang: language, signal })
            .catch(() => ({ items: [] as ConsentPurposeItem[] })),
          apiClient.contacts.list({ signal }).catch(() => ({ contacts: [] as TrustedContactItem[] })),
          apiClient.safety.incoming({ signal }).catch(() => ({
            incomingAlerts: [] as IncomingTrustedAlertItem[],
          })),
          apiClient.location.list({ signal }).catch(() => ({
            active: [] as LocationShareItem[],
            incoming: [] as LocationShareItem[],
          })),
          apiClient.safety.nearby({ signal }).catch(() => ({
            eligible: false,
            presence: null,
            alerts: [] as NearbyAlertItem[],
          })),
        ]);
        if (signal?.aborted) return;
        setEvents(evRes.events);
        setConsents(consRes.items);
        setContacts(contactsRes.contacts);
        setIncomingAlerts(incRes.incomingAlerts);
        setIncomingShares(locRes.incoming);
        setNearbyEligible(nearRes.eligible);
        setNearbyPresence(nearRes.presence);
        setNearbyAlerts(nearRes.alerts);
        if (
          typeof window !== "undefined" &&
          "Notification" in window &&
          Notification.permission === "granted"
        ) {
          for (const a of nearRes.alerts) {
            if (!a.response_action && !notifiedNearbyRef.current.has(a.delivery_id)) {
              notifiedNearbyRef.current.add(a.delivery_id);
              new Notification(tr("My cycle"), {
                body:
                  a.camouflaged_notice ||
                  tr("Your period might come today. Don't forget your pads!"),
              });
            }
          }
        }
        setLoadError(null);
      } catch (err) {
        if (signal?.aborted) return;
        setLoadError(
          err instanceof ApiError
            ? tr.label(err.code)
            : tr("Could not reach the server. Please try again."),
        );
      }
    },
    [language, tr, userIsGuest],
  );

  useEffect(() => {
    if (page === "incidents") return;
    const controller = new AbortController();
    queueMicrotask(() => {
      void loadAll(controller.signal);
    });
    return () => controller.abort();
  }, [loadAll, page]);

  useEffect(() => {
    if (recState !== "recording") return;
    const id = setInterval(() => {
      setRecSeconds((s) => {
        if (s >= 119 && recorderRef.current?.state === "recording") {
          recorderRef.current.stop();
        }
        return s + 1;
      });
    }, 1000);
    return () => clearInterval(id);
  }, [recState]);

  useEffect(() => {
    const panic = () => {
      setArmed(false);
      if (recorderRef.current?.state === "recording") {
        recorderRef.current.stop();
      }
      stopTracks();
    };
    const hidden = () => {
      if (document.hidden) {
        setArmed(false);
        if (recorderRef.current?.state === "recording") {
          recorderRef.current.stop();
          stopTracks();
        }
      }
    };
    window.addEventListener("adey:stop-device", panic);
    document.addEventListener("visibilitychange", hidden);
    return () => {
      window.removeEventListener("adey:stop-device", panic);
      document.removeEventListener("visibilitychange", hidden);
      if (tapTimerRef.current) clearTimeout(tapTimerRef.current);
      stopTracks();
    };
  }, [setArmed, stopTracks]);

  useEffect(() => {
    if (!armed) return;
    const timeout = setTimeout(() => setArmed(false), 600_000);
    return () => clearTimeout(timeout);
  }, [armed, setArmed]);

  // Keep live GPS pings and repeat alerts running silently while active
  useEffect(() => {
    if (!activeModeEvent || userIsGuest) return;
    const intervalSec = Math.max(15, guard?.interval ?? 30);
    const locTimer =
      activeModeEvent.location_session_id && hasLocationConsent
        ? setInterval(() => {
            void getFastBrowserCoords(2500).then((coords) => {
              if (coords && activeModeEvent.location_session_id) {
                void apiClient.location
                  .ping(activeModeEvent.location_session_id, coords.lat, coords.lng)
                  .catch(() => {});
              }
            });
          }, 30_000)
        : null;
    const pingTimer = setInterval(() => {
      if (!document.hidden) {
        void apiClient.safety
          .repeat(activeModeEvent.id)
          .then((res) => {
            setEvents((prev) =>
              (prev ?? []).map((item) => (item.id === res.event.id ? res.event : item)),
            );
          })
          .catch(() => {});
      }
    }, intervalSec * 1000);
    return () => {
      if (locTimer) clearInterval(locTimer);
      clearInterval(pingTimer);
    };
  }, [activeModeEvent, guard?.interval, hasLocationConsent, userIsGuest]);

  const triggerSafety = useCallback(
    async (method: "button" | "voice" | "shake") => {
      if (mode === "duress" && !hasAudioConsent) {
        setActionError(tr("Allow voice evidence permission first to use Duress."));
        return;
      }

      setBusy(true);
      setActionError(null);
      setStatusNotice(null);
      setTapPrimed(false);
      if (tapTimerRef.current) {
        clearTimeout(tapTimerRef.current);
        tapTimerRef.current = null;
      }

      try {
        const shouldRecord = mode === "duress" || (autoRecordEnabled && hasAudioConsent);
        if (shouldRecord) {
          void startRecorder();
        }

        const shouldCollectCoords =
          hasLocationConsent || (mode === "sos" && guardNearby && hasNearbyBroadcastConsent);
        const coords = shouldCollectCoords ? await getFastBrowserCoords(2500) : null;
        let locationSessionId: string | null = null;

        if (hasLocationConsent && confirmedContacts.length > 0) {
          try {
            const shareRes = await apiClient.location.start({
              purpose: "sos",
              durationMinutes: 60,
              recipientContactIds: confirmedContacts.map((c) => c.id),
            });
            locationSessionId = shareRes.share.id;
            if (coords) {
              await apiClient.location
                .ping(locationSessionId, coords.lat, coords.lng)
                .catch(() => {});
            }
          } catch {
            locationSessionId = null;
          }
        }

        const shouldNotifyNearby =
          mode === "sos" && guardNearby && hasNearbyBroadcastConsent && Boolean(coords);

        const res = await apiClient.safety.trigger({
          action: mode,
          triggerMethod: method,
          ...(locationSessionId ? { locationSessionId } : {}),
          ...(coords ? { lat: coords.lat, lng: coords.lng } : {}),
          ...(triggerNote.trim() ? { note: triggerNote.trim() } : {}),
          notifyNearbyUsers: shouldNotifyNearby,
        });

        pendingUploadEventIdRef.current = res.event.id;
        setEvents((prev) => [
          res.event,
          ...(prev ?? []).filter((e) => e.id !== res.event.id),
        ]);
        setArmed(false);
        setTriggerNote("");

        if (mode === "duress") {
          setDuressCoverActive(true);
          setCoverUnlockError(null);
        } else {
          const failedDeliveries = res.event.deliveries.filter(
            (d) => d.delivery_status === "failed",
          );
          const liveDeliveries = res.event.deliveries.filter(
            (d) => d.delivery_status === "delivered" && !d.is_simulated,
          );
          if (failedDeliveries.length > 0) {
            setActionError(
              tr(
                "Some alert deliveries failed. No live emergency dispatch occurred—call 7711 or 907 directly if you need urgent help.",
              ),
            );
          } else if (liveDeliveries.length > 0) {
            setStatusNotice(
              tr(
                "In-app alert delivered to your trusted contact(s). Helpline and SMS remain simulated in this prototype.",
              ),
            );
          } else {
            setStatusNotice(
              tr(
                "SOS recorded in prototype mode only. No live helpline or external SMS was sent—call 7711 or 907 directly.",
              ),
            );
          }
        }
      } catch (err) {
        setActionError(
          err instanceof ApiError
            ? tr.label(err.code)
            : tr("Could not reach the server. Please try again."),
        );
      } finally {
        setBusy(false);
      }
    },
    [
      autoRecordEnabled,
      confirmedContacts,
      guardNearby,
      hasAudioConsent,
      hasLocationConsent,
      hasNearbyBroadcastConsent,
      mode,
      setArmed,
      startRecorder,
      tr,
      triggerNote,
    ],
  );

  const triggerSafetyRef = useRef(triggerSafety);
  useEffect(() => {
    triggerSafetyRef.current = triggerSafety;
  }, [triggerSafety]);
  const defaultPhrase =
    mode === "duress" ? DEFAULT_DURESS_PHRASE : DEFAULT_SOS_PHRASE;
  const guardPhraseRef = useRef(guard?.phrase ?? defaultPhrase);
  useEffect(() => {
    guardPhraseRef.current = guard?.phrase ?? defaultPhrase;
  }, [guard?.phrase, defaultPhrase]);

  async function requestAndArmVoice(): Promise<boolean> {
    setMicStatus("checking");
    const res = await checkMicrophoneReady();
    setMicStatus(res);
    if (res === "ready") {
      setActionError(null);
      setPermissionNotice(false);
      if (!document.hidden) setArmed(true);
      return true;
    }
    setArmed(false);
    setActionError(
      res === "unsupported"
        ? tr("Voice activation is unavailable in this browser. Use the button trigger.")
        : tr(
            "Microphone access is required for voice mode. Please allow microphone permission in your browser to use this feature.",
          ),
    );
    return false;
  }

  async function selectTriggerMethod(nextMethod: "button" | "voice" | "shake") {
    if (!guard || guard.method === nextMethod) return;
    if (nextMethod === "voice") {
      const ready = await requestAndArmVoice();
      if (!ready) return;
    }
    setArmed(false);
    setPermissionNotice(false);
    setTapPrimed(false);
    setActionError(null);
    setStatusNotice(null);
    setHeard("");
    setShakeCount(0);
    setMotionSensorState("idle");
    setSpeechLangOverride(null);
    await act({
      type: "guard",
      mode,
      method: nextMethod,
      phrase: guard.phrase || defaultPhrase,
      interval: guard.interval,
      nearby: guard.nearby,
    });
  }

  async function saveInlinePhrase(e: React.FormEvent) {
    e.preventDefault();
    if (!guard) return;
    const clean = phraseDraft.trim();
    if (clean.length < 3 || clean.length > 60) {
      setActionError(tr("Trigger phrase must be 3–60 characters."));
      return;
    }
    setActionError(null);
    const ok = await act({
      type: "guard",
      mode,
      method: guard.method,
      phrase: clean,
      interval: guard.interval,
      nearby: guard.nearby,
    });
    if (ok) {
      setEditingPhrase(false);
      setStatusNotice(tr("Trigger phrase updated."));
    }
  }

  function handleDoubleTapTrigger() {
    if (busy) return;
    if (mode === "duress" && !hasAudioConsent) return;
    if (!tapPrimed) {
      setTapPrimed(true);
      setActionError(null);
      if (tapTimerRef.current) clearTimeout(tapTimerRef.current);
      tapTimerRef.current = setTimeout(() => {
        setTapPrimed(false);
        tapTimerRef.current = null;
      }, 2200);
      return;
    }
    void triggerSafety("button");
  }

  useEffect(() => {
    if (!guard || guard.method !== "voice") return;
    let cancelled = false;
    queueMicrotask(() => setMicStatus("checking"));
    void checkMicrophoneReady().then((res) => {
      if (cancelled) return;
      setMicStatus(res);
      if (res === "ready" && !document.hidden) {
        setArmed(true);
      } else if (res === "off") {
        setArmed(false);
        setActionError(
          tr(
            "Microphone access is required for voice mode. Please allow microphone permission in your browser to use this feature.",
          ),
        );
      }
    });
    return () => {
      cancelled = true;
    };
  }, [guard, setArmed, tr]);

  useEffect(() => {
    if (!guard || !armed || guard.method !== "voice") return;
    const Ctor = speechCtor();
    if (!Ctor) return;
    const recognition = new Ctor();
    const baseLang = tr.locale.split("-")[0];
    recognition.lang = speechLangOverride ?? SPEECH_LOCALE_MAP[baseLang] ?? "en-US";
    recognition.continuous = true;
    recognition.interimResults = true;
    recognition.maxAlternatives = 5;
    let active = true;
    let triggered = false;
    let pendingAudioCheck = false;
    let audioCheckInFlight = false;
    let restartTimer: ReturnType<typeof setTimeout> | null = null;
    let sampler: WakeAudioSampler | null = null;

    const handleMatchedPhrase = () => {
      if (!active || triggered) return;
      triggered = true;
      active = false;
      sampler?.stop();
      sampler = null;
      try {
        if (recognition.abort) recognition.abort();
        else recognition.stop();
      } catch {}
      setArmed(false);
      setStatusNotice(tr("Trigger phrase heard. Sending alert…"));
      // Brief pause lets Android/iOS/desktop release the mic before MediaRecorder starts.
      setTimeout(() => {
        void triggerSafetyRef.current("voice");
      }, 160);
    };

    void startWakeAudioSampler((blob) => {
      if (!active || triggered || !pendingAudioCheck || audioCheckInFlight) return;
      pendingAudioCheck = false;
      audioCheckInFlight = true;
      void verifyWakePhraseAudio(blob, guardPhraseRef.current, baseLang)
        .then((res) => {
          if (!active || triggered) return;
          if (res.transcript) setHeard(res.transcript);
          if (res.matched) handleMatchedPhrase();
        })
        .finally(() => {
          audioCheckInFlight = false;
        });
    }).then((s) => {
      if (!active) {
        s?.stop();
      } else {
        sampler = s;
      }
    });

    recognition.onresult = (event) => {
      if (!active || triggered) return;
      const { matched, heard: text } = recognitionEventMatches(
        event,
        guardPhraseRef.current,
      );
      if (text) setHeard(text);
      if (matched) {
        handleMatchedPhrase();
      } else if (text && !audioCheckInFlight) {
        pendingAudioCheck = true;
        sampler?.flushNow();
      }
    };
    recognition.onerror = (ev) => {
      if (!active || triggered) return;
      const code = ev?.error ?? "";
      if (code === "no-speech" || code === "aborted") return;
      if (code === "language-not-supported" && recognition.lang !== "en-US") {
        setSpeechLangOverride("en-US");
        return;
      }
      active = false;
      setArmed(false);
      if (code === "not-allowed" || code === "service-not-allowed") {
        setMicStatus("off");
        setActionError(
          tr("Microphone permission is needed for voice activation. Allow it in your browser or use the button trigger."),
        );
      } else {
        setStatusNotice(
          tr("Voice listening stopped in this browser. Tap to listen again or use the button trigger."),
        );
      }
    };
    recognition.onend = () => {
      if (active && !triggered && !document.hidden) {
        restartTimer = setTimeout(() => {
          if (!active || triggered || document.hidden) return;
          try {
            recognition.start();
          } catch {
            setArmed(false);
          }
        }, 250);
      }
    };
    try {
      recognition.start();
    } catch {
      queueMicrotask(() => {
        setArmed(false);
        setStatusNotice(tr("Could not start voice listener. Tap to retry or use button trigger."));
      });
    }
    return () => {
      active = false;
      if (restartTimer) clearTimeout(restartTimer);
      sampler?.stop();
      sampler = null;
      try {
        if (recognition.abort) recognition.abort();
        else recognition.stop();
      } catch {}
    };
  }, [armed, guard, speechLangOverride, setArmed, tr]);

  useEffect(() => {
    if (!guard || !armed || guard.method !== "shake") return;
    let count = 0;
    let last = 0;
    let sawSensorReading = false;
    queueMicrotask(() => {
      setShakeCount(0);
      setMotionSensorState("checking");
    });

    const sensorTimer = setTimeout(() => {
      if (!sawSensorReading) {
        setMotionSensorState("unavailable");
      }
    }, 1500);

    const onMotion = (event: DeviceMotionEvent) => {
      const linear = event.acceleration;
      const withGravity = event.accelerationIncludingGravity;
      let dynamicForce = 0;

      if (
        linear &&
        (linear.x !== null || linear.y !== null || linear.z !== null)
      ) {
        sawSensorReading = true;
        setMotionSensorState("available");
        dynamicForce = Math.hypot(linear.x ?? 0, linear.y ?? 0, linear.z ?? 0);
      } else if (
        withGravity &&
        (withGravity.x !== null || withGravity.y !== null || withGravity.z !== null)
      ) {
        sawSensorReading = true;
        setMotionSensorState("available");
        const total = Math.hypot(
          withGravity.x ?? 0,
          withGravity.y ?? 0,
          withGravity.z ?? 0,
        );
        dynamicForce = Math.abs(total - 9.81);
      } else {
        return;
      }

      const now = Date.now();
      if (dynamicForce > 13.5 && now - last > 350) {
        if (last > 0 && now - last > 2500) {
          count = 0;
        }
        last = now;
        count += 1;
        setShakeCount(Math.min(3, count));
        if (typeof navigator !== "undefined" && typeof navigator.vibrate === "function") {
          navigator.vibrate(45);
        }
        if (count >= 3) {
          clearTimeout(sensorTimer);
          setArmed(false);
          setShakeCount(0);
          setStatusNotice(tr("Shake gesture detected. Sending alert…"));
          void triggerSafetyRef.current("shake");
        }
      }
    };
    window.addEventListener("devicemotion", onMotion);
    return () => {
      clearTimeout(sensorTimer);
      window.removeEventListener("devicemotion", onMotion);
    };
  }, [armed, guard, setArmed, tr]);

  if (!data) return null;

  const tabs: [string, string][] = [
    ["emergency", t("emergencySosTab")],
    ["duress", t("duressTab")],
    ["helplines", tr("Helplines")],
    ["incidents", t("incidentTab")],
  ];

  if (page === "helplines") {
    return (
      <>
        <Tabs items={tabs} active="helplines" />
        <HelplinesView />
      </>
    );
  }

  if (page === "incidents") {
    return (
      <>
        <Tabs items={tabs} active="incidents" />
        <IncidentFeature />
      </>
    );
  }

  async function enableConsent(purpose: string) {
    setSetupBusy(purpose);
    setActionError(null);
    try {
      await apiClient.consents.set(purpose, true);
      const refreshed = await apiClient.consents.list();
      setConsents(refreshed.items);
      setStatusNotice(tr("Permission saved."));
    } catch (err) {
      setActionError(
        err instanceof ApiError ? tr.label(err.code) : tr("Could not save consent."),
      );
    } finally {
      setSetupBusy(null);
    }
  }

  async function armListener() {
    if (!guard) return;
    setPermissionNotice(false);
    setActionError(null);
    setStatusNotice(null);
    if (guard.method === "voice") {
      if (!speechCtor()) {
        setStatusNotice(
          tr("Browser speech recognition isn’t supported here. Use the button trigger below instead."),
        );
        return;
      }
      if (navigator.mediaDevices?.getUserMedia) {
        try {
          const probe = await navigator.mediaDevices.getUserMedia({ audio: true });
          probe.getTracks().forEach((track) => track.stop());
        } catch {
          setActionError(
            tr("Microphone access was denied. Allow microphone permission in your browser or use the button trigger."),
          );
          return;
        }
      }
    }
    if (guard.method === "shake") {
      if (typeof DeviceMotionEvent === "undefined") {
        setMotionSensorState("unavailable");
        setStatusNotice(
          tr("Motion sensor isn’t available in this browser. Use the button or voice trigger instead."),
        );
        return;
      }
      const motion = DeviceMotionEvent as unknown as {
        requestPermission?: () => Promise<string>;
      };
      if (typeof motion.requestPermission === "function") {
        try {
          if ((await motion.requestPermission()) !== "granted") {
            setStatusNotice(tr("Motion sensor permission declined."));
            return;
          }
        } catch {
          setStatusNotice(tr("Motion sensor permission could not be granted."));
          return;
        }
      }
      setShakeCount(0);
    }
    setHeard("");
    setArmed(true);
  }

  async function resolveAlert(
    eventId: string,
    resolution: "cancel" | "false_alarm",
    explicitPin?: string,
  ): Promise<boolean> {
    setBusy(true);
    setActionError(null);
    setCoverUnlockError(null);
    try {
      if (recorderRef.current?.state === "recording") {
        pendingUploadEventIdRef.current = eventId;
        await stopRecorder();
      }
      const evObj = events?.find((item) => item.id === eventId);
      if (evObj?.location_session_id) {
        await apiClient.location.stop(evObj.location_session_id).catch(() => {});
      }
      const pin = explicitPin?.trim() || undefined;
      const res =
        resolution === "cancel"
          ? await apiClient.safety.cancel(eventId, pin)
          : await apiClient.safety.falseAlarm(eventId, pin);
      setEvents((prev) =>
        (prev ?? []).map((item) => (item.id === eventId ? res.event : item)),
      );
      setDuressCoverActive(false);
      setStatusNotice(
        resolution === "cancel" ? tr("You are marked safe.") : tr("Marked as false alarm."),
      );
      return true;
    } catch (err) {
      const msg =
        err instanceof ApiError && err.code === "invalid_duress_pin"
          ? tr("Incorrect passcode.")
          : err instanceof ApiError
            ? tr.label(err.code)
            : tr("Could not update alert.");
      setCoverUnlockError(msg);
      setActionError(msg);
      return false;
    } finally {
      setBusy(false);
    }
  }

  async function turnOffNearbyAvailability() {
    setBusy(true);
    setActionError(null);
    try {
      const res = await apiClient.safety.setNearbyPresence({ isAvailable: false });
      setNearbyPresence(res.presence);
    } catch (err) {
      setActionError(err instanceof ApiError ? tr.label(err.code) : tr("Could not update responder status."));
    } finally {
      setBusy(false);
    }
  }

  async function confirmAndEnableNearby() {
    setBusy(true);
    setActionError(null);
    try {
      const coords = await getFastBrowserCoords(3000);
      if (!coords) {
        setShowNearbyModal(false);
        setActionError(tr("Allow browser location to share coarse nearby availability."));
        return;
      }
      const res = await apiClient.safety.setNearbyPresence({
        isAvailable: true,
        lat: coords.lat,
        lng: coords.lng,
        radiusMeters: 1000,
        durationMinutes: 30,
      });
      setNearbyPresence(res.presence);
      setShowNearbyModal(false);
      setStatusNotice(
        tr("Nearby responder mode active for 30 min. Incoming alerts stay disguised as cycle reminders."),
      );
    } catch (err) {
      setShowNearbyModal(false);
      setActionError(err instanceof ApiError ? tr.label(err.code) : tr("Could not update responder status."));
    } finally {
      setBusy(false);
    }
  }

  async function showDirectionsToSender(destLat: number, destLng: number) {
    setAlertRouteBusy(true);
    setActionError(null);
    try {
      const coords = await getFastBrowserCoords(2500);
      if (!coords) {
        setActionError(tr("Share your browser location to draw directions inside Adey."));
        return;
      }
      setAlertViewerCoords(coords);
      const routeRes = await apiClient.directions.get(coords, { lat: destLat, lng: destLng }, "walking");
      setAlertRoute(routeRes);
    } catch (err) {
      setActionError(err instanceof ApiError ? tr.label(err.code) : tr("Could not load directions."));
    } finally {
      setAlertRouteBusy(false);
    }
  }

  return (
    <>
      {duressCoverActive && (
        <DuressCoverOverlay
          busy={busy}
          unlockError={coverUnlockError}
          onUnlock={(pin) => {
            if (activeDuressEvent) {
              void resolveAlert(activeDuressEvent.id, "cancel", pin);
            } else {
              setDuressCoverActive(false);
            }
          }}
        />
      )}

      <Tabs items={tabs} active={page} />
      <Title
        title={mode === "duress" ? tr("Silent duress") : tr("Emergency SOS")}
        description={
          mode === "duress"
            ? tr(
                "Quietly alert contacts, capture voice evidence, and switch right away to the My Cycle cover screen.",
              )
            : tr(
                "Double-tap when you are in danger to alert trusted contacts and log a prototype helpline ping.",
              )
        }
      />
      <Notice>
        {mode === "duress"
          ? tr(
              "Prototype alert mode: Silent duress records encrypted foreground audio and logs simulated contact/helpline alerts while hiding behind My Cycle. No live police dispatch is triggered.",
            )
          : tr(
              "Prototype alert mode: Helpline and SMS alerts run in simulated mode unless an external gateway is configured. No police or ambulance dispatch is triggered automatically—call 7711 or 907 directly when safe.",
            )}
      </Notice>

      {userIsGuest ? (
        <Card>
          <h2>{tr("Sign in for live SOS alerts")}</h2>
          <p className="field-hint">
            {tr(
              "Live SOS signals, trusted contact alerts, and voice evidence require a registered Adey account. Call 7711 anytime for urgent support.",
            )}
          </p>
          <div className="action-row">
            <a className="button button-primary" href="tel:7711">
              {tr("Call 24h Helpline (7711)")}
            </a>
            <ButtonLink
              variant="secondary"
              href={`/signin?next=${encodeURIComponent(route(mode === "duress" ? "duress" : "emergency"))}`}
            >
              {tr("Sign in")}
            </ButtonLink>
          </div>
        </Card>
      ) : loading ? (
        <Skeleton />
      ) : (
        <>
          {loadError && <Alert>{loadError}</Alert>}
          {actionError && <Alert>{actionError}</Alert>}
          {statusNotice && (
            <p className="status-pill" role="status">
              {statusNotice}
            </p>
          )}

          {mode === "sos" && activeSosEvent ? (
            <Card className="sos-hero-card">
              <div className="sos-helpline-strip">
                <div>
                  <strong>{tr("SOS alert is active")}</strong>
                  <p className="field-hint">
                    {activeSosEvent.honest_status_notice
                      ? tr(activeSosEvent.honest_status_notice)
                      : tr(
                          "Prototype alert delivery uses simulated helpline/SMS adapters. No live police or emergency dispatch is performed.",
                        )}
                  </p>
                </div>
                <div className="action-row">
                  <a className="button button-secondary" href="tel:7711">
                    {tr("Call 7711")}
                  </a>
                  <a className="button button-quiet" href="tel:907">
                    {tr("Call 907")}
                  </a>
                </div>
              </div>

              {(() => {
                const failed = activeSosEvent.deliveries.filter(
                  (d) => d.delivery_status === "failed",
                );
                const liveDelivered = activeSosEvent.deliveries.filter(
                  (d) => d.delivery_status === "delivered" && !d.is_simulated,
                );
                return (
                  <>
                    {(failed.length > 0 || liveDelivered.length === 0) && (
                      <Alert>
                        {failed.length > 0
                          ? tr(
                              "One or more alert deliveries failed. No live emergency service was contacted—call 7711 or 907 directly if you need immediate help.",
                            )
                          : tr(
                              "No live external contact or emergency dispatch was reached. Only simulated/logged records were created—call 7711 or 907 directly when safe.",
                            )}
                      </Alert>
                    )}
                    {activeSosEvent.deliveries.length > 0 && (
                      <div className="sos-delivery-list" aria-label={tr("Alert delivery status")}>
                        {activeSosEvent.deliveries.map((d) => {
                          const statusText =
                            d.delivery_status === "failed"
                              ? tr("Failed")
                              : d.delivery_status === "acknowledged"
                                ? tr("Acknowledged")
                                : d.is_simulated
                                  ? tr("Simulated (prototype)")
                                  : tr("Delivered");
                          return (
                            <div key={d.id} className="sos-delivery-row">
                              <span>
                                <strong>{d.recipient_ref}</strong> · {tr.label(d.channel)}
                              </span>
                              <span
                                className={`status-pill ${d.delivery_status === "failed" ? "is-failed" : ""}`}
                              >
                                {statusText}
                              </span>
                            </div>
                          );
                        })}
                      </div>
                    )}
                  </>
                );
              })()}

              {recState === "recording" && (
                <div className="sos-recording-bar" role="status">
                  <span>
                    <strong>{tr("Recording voice evidence")}</strong> · {recSeconds}s
                  </span>
                  <Button variant="secondary" onClick={() => void stopRecorder()}>
                    {tr("Stop recording")}
                  </Button>
                </div>
              )}

              <div className="action-row">
                <Button
                  variant="primary"
                  loading={busy}
                  onClick={() => void resolveAlert(activeSosEvent.id, "cancel")}
                >
                  {tr("I am safe · End SOS")}
                </Button>
                <Button
                  variant="quiet"
                  disabled={busy}
                  onClick={() => void resolveAlert(activeSosEvent.id, "false_alarm")}
                >
                  {tr("False alarm")}
                </Button>
              </div>
            </Card>
          ) : mode === "duress" && !hasAudioConsent ? (
            <Card className="sos-hero-card">
              <h2>{tr("Voice evidence permission required")}</h2>
              <p className="field-hint">
                {tr(
                  "Silent duress is built to capture encrypted foreground voice evidence while disguising your screen. Allow voice evidence permission first to enable Duress.",
                )}
              </p>
              <div className="action-row">
                <Button
                  variant="primary"
                  loading={setupBusy === audioPurpose}
                  onClick={() => void enableConsent(audioPurpose)}
                >
                  {tr("Allow voice evidence & enable Duress")}
                </Button>
                <Go page="sos-settings">{tr("Set Duress PIN")}</Go>
              </div>
            </Card>
          ) : mode === "duress" && activeDuressEvent ? (
            <Card className="sos-hero-card">
              <h2>{tr("Silent duress is active")}</h2>
              <p className="field-hint">
                {tr(
                  "Switch back to the My Cycle screen to keep this hidden, and tap Log period with your passcode when you are safe.",
                )}
              </p>
              <div className="action-row">
                <Button
                  variant="primary"
                  onClick={() => {
                    setCoverUnlockError(null);
                    setDuressCoverActive(true);
                  }}
                >
                  {tr("Open My Cycle cover")}
                </Button>
              </div>
            </Card>
          ) : (
            <Card className={`sos-hero-card ${mode === "duress" ? "is-duress" : ""}`}>
              <div
                className="sos-method-switcher"
                role="group"
                aria-label={tr("Activation method")}
              >
                {(
                  [
                    ["button", tr("Button"), mode === "duress" ? "lock" : "shield"],
                    ["voice", tr("Voice"), "mic"],
                    ["shake", tr("Shake"), "pulse"],
                  ] as const
                ).map(([key, label, iconName]) => {
                  const selected = (guard?.method ?? "button") === key;
                  return (
                    <button
                      key={key}
                      type="button"
                      className={`sos-method-tab ${selected ? "is-selected" : ""}`}
                      aria-pressed={selected}
                      disabled={busy || featureBusy}
                      onClick={() => void selectTriggerMethod(key)}
                    >
                      <Icon name={iconName} width="15" height="15" />
                      <span>{label}</span>
                    </button>
                  );
                })}
              </div>

              <div className="sos-center-stage">
                {guard?.method === "voice" ? (
                  <>
                    <div
                      className={`sos-circle-halo ${mode === "duress" ? "duress" : ""} ${armed ? "primed" : ""}`}
                    >
                      <button
                        type="button"
                        disabled={busy}
                        className={`sos-double-tap-btn ${mode === "duress" ? "duress" : ""} ${armed ? "primed" : ""}`}
                        onClick={() => {
                          if (armed) {
                            setArmed(false);
                          } else {
                            void requestAndArmVoice();
                          }
                        }}
                      >
                        <span className="sos-circle-icon" aria-hidden="true">
                          <Icon name="mic" width="26" height="26" />
                        </span>
                        <span className="sos-circle-title">
                          {busy
                            ? tr("Sending…")
                            : armed
                              ? tr("Listening…")
                              : mode === "duress"
                                ? tr("Voice duress")
                                : tr("Voice SOS")}
                        </span>
                        <small className="sos-circle-sub">
                          {armed
                            ? tr("Tap to stop listening")
                            : tr("Tap to start voice listener")}
                        </small>
                      </button>
                    </div>

                    {armed ? (
                      <div className="sos-sensor-status" role="status">
                        <p className="sos-stage-caption">
                          {micStatus === "ready"
                            ? tr("Microphone is ON — listening for")
                            : tr("Say your phrase out loud while this screen stays open:")}{" "}
                          <strong>“{guard.phrase}”</strong>
                        </p>
                        {heard && (
                          <p className="field-hint">
                            {tr("Heard")}: “{heard}”
                          </p>
                        )}
                      </div>
                    ) : (
                      <div className="sos-phrase-row">
                        {micStatus === "off" && (
                          <div className="stack-sm">
                            <p className="field-hint">
                              {tr(
                                "Microphone access is required for voice mode. Please allow microphone permission in your browser to use this feature.",
                              )}
                            </p>
                            <Button
                              type="button"
                              variant="secondary"
                              onClick={() => void requestAndArmVoice()}
                            >
                              {tr("Enable microphone")}
                            </Button>
                          </div>
                        )}
                        {micStatus === "unsupported" && (
                          <p className="field-hint">
                            {tr("Voice activation is unavailable in this browser. Use the button trigger.")}
                          </p>
                        )}
                        {editingPhrase ? (
                          <form className="sos-phrase-form" onSubmit={(e) => void saveInlinePhrase(e)}>
                            <input
                              className="input"
                              minLength={3}
                              maxLength={60}
                              required
                              value={phraseDraft}
                              onChange={(e) => setPhraseDraft(e.target.value)}
                              aria-label={tr("Trigger phrase (3–60 characters)")}
                            />
                            <Button type="submit" loading={featureBusy}>
                              {tr("Save")}
                            </Button>
                            <Button
                              variant="quiet"
                              type="button"
                              onClick={() => setEditingPhrase(false)}
                            >
                              {tr("Cancel")}
                            </Button>
                          </form>
                        ) : (
                          <p className="sos-stage-caption">
                            {tr("Trigger phrase")}: <strong>“{guard.phrase}”</strong> ·{" "}
                            <button
                              type="button"
                              className="sos-inline-link"
                              onClick={() => {
                                setPhraseDraft(guard.phrase);
                                setEditingPhrase(true);
                              }}
                            >
                              {tr("Change")}
                            </button>
                          </p>
                        )}
                      </div>
                    )}

                    <div className="sos-fallback-bar">
                      <Button
                        variant={tapPrimed ? "primary" : "secondary"}
                        disabled={busy}
                        onClick={handleDoubleTapTrigger}
                      >
                        {tapPrimed
                          ? tr("Tap again to send now")
                          : tr("Send with button instead")}
                      </Button>
                      {tapPrimed && (
                        <Button variant="quiet" onClick={() => setTapPrimed(false)}>
                          {tr("Cancel")}
                        </Button>
                      )}
                    </div>
                  </>
                ) : guard?.method === "shake" ? (
                  <>
                    <div
                      className={`sos-circle-halo ${mode === "duress" ? "duress" : ""} ${armed ? "primed" : ""}`}
                    >
                      <button
                        type="button"
                        disabled={busy}
                        className={`sos-double-tap-btn ${mode === "duress" ? "duress" : ""} ${armed ? "primed" : ""}`}
                        onClick={() => {
                          if (armed) {
                            setArmed(false);
                            setShakeCount(0);
                            setMotionSensorState("idle");
                          } else {
                            setPermissionNotice(true);
                          }
                        }}
                      >
                        <span className="sos-circle-icon" aria-hidden="true">
                          <Icon name="pulse" width="26" height="26" />
                        </span>
                        <span className="sos-circle-title">
                          {busy
                            ? tr("Sending…")
                            : armed
                              ? `${shakeCount} / 3`
                              : mode === "duress"
                                ? tr("Shake duress")
                                : tr("Shake SOS")}
                        </span>
                        <small className="sos-circle-sub">
                          {armed
                            ? tr("Shake 3× firmly · Tap to disarm")
                            : tr("Tap to arm shake trigger")}
                        </small>
                      </button>
                    </div>

                    {armed ? (
                      <div className="sos-sensor-status" role="status">
                        <p className="sos-stage-caption">
                          {motionSensorState === "unavailable"
                            ? tr("No motion sensor detected on this device/browser. Use the button trigger below instead.")
                            : tr("Shake your phone firmly 3 times within 2 seconds while this screen stays open.")}
                        </p>
                      </div>
                    ) : (
                      <p className="sos-stage-caption">
                        {mode === "duress"
                          ? tr("Arm motion detection, then shake 3 times firmly to silently record and hide behind My Cycle.")
                          : tr("Arm motion detection, then shake 3 times firmly to send your SOS alert.")}
                      </p>
                    )}

                    <div className="sos-fallback-bar">
                      <Button
                        variant={tapPrimed ? "primary" : "secondary"}
                        disabled={busy}
                        onClick={handleDoubleTapTrigger}
                      >
                        {tapPrimed
                          ? tr("Tap again to send now")
                          : tr("Send with button instead")}
                      </Button>
                      {tapPrimed && (
                        <Button variant="quiet" onClick={() => setTapPrimed(false)}>
                          {tr("Cancel")}
                        </Button>
                      )}
                    </div>
                  </>
                ) : (
                  <>
                    <div
                      className={`sos-circle-halo ${mode === "duress" ? "duress" : ""} ${tapPrimed ? "primed" : ""}`}
                    >
                      <button
                        type="button"
                        disabled={busy}
                        className={`sos-double-tap-btn ${mode === "duress" ? "duress" : ""} ${tapPrimed ? "primed" : ""}`}
                        onClick={handleDoubleTapTrigger}
                      >
                        <span className="sos-circle-icon" aria-hidden="true">
                          <Icon name={mode === "duress" ? "lock" : "shield"} width="26" height="26" />
                        </span>
                        <span className="sos-circle-title">
                          {busy
                            ? tr("Sending…")
                            : tapPrimed
                              ? tr("Tap again")
                              : mode === "duress"
                                ? tr("Silent duress")
                                : "SOS"}
                        </span>
                        <small className="sos-circle-sub">
                          {tapPrimed
                            ? mode === "duress"
                              ? tr("Send & hide screen")
                              : tr("Send alert now")
                            : tr("Double-tap to activate")}
                        </small>
                      </button>
                    </div>

                    <p className="sos-stage-caption">
                      {tapPrimed
                        ? tr("Tap the circle once more within 2 seconds to confirm.")
                        : mode === "duress"
                          ? tr("Quietly records encrypted audio and switches to the My Cycle cover screen.")
                          : tr("Alerts your trusted contacts and 24h helpline with your location.")}
                    </p>

                    {tapPrimed && (
                      <Button variant="quiet" onClick={() => setTapPrimed(false)}>
                        {tr("Cancel tap")}
                      </Button>
                    )}
                  </>
                )}
              </div>

              {permissionNotice && guard && (
                <div className="alert">
                  <p>
                    {guard.method === "voice"
                      ? tr("Microphone listens only for your trigger phrase while this screen stays open.")
                      : tr("Motion sensor listens for 3 firm shakes only while this screen stays open.")}
                  </p>
                  <div className="action-row">
                    <Button variant="primary" onClick={() => void armListener()}>
                      {tr("Continue")}
                    </Button>
                    <Button variant="quiet" onClick={() => setPermissionNotice(false)}>
                      {tr("Not now")}
                    </Button>
                  </div>
                </div>
              )}

              <div className="sos-details-panel">
                <h2 className="sos-details-heading">{tr("What happens & readiness details")}</h2>
                <div className="sos-detail-list" aria-label={tr("Safety setup")}>
                  <div className="sos-detail-row">
                    <span
                      className={`sos-detail-icon ${hasContactConsent && confirmedContacts.length > 0 ? "ready" : "pending"}`}
                      aria-hidden="true"
                    >
                      <Icon
                        name={hasContactConsent && confirmedContacts.length > 0 ? "check" : "people"}
                        width="16"
                        height="16"
                      />
                    </span>
                    <div className="sos-detail-copy">
                      <strong>{tr("Trusted contacts")}</strong>
                      <p>
                        {!hasContactConsent
                          ? tr("Allow Adey to alert your emergency contacts when you trigger.")
                          : confirmedContacts.length > 0
                            ? `${confirmedContacts.length} ${
                                confirmedContacts.length === 1
                                  ? tr("confirmed contact will be notified.")
                                  : tr("confirmed contacts will be notified.")
                              }`
                            : tr("No confirmed contacts yet. Add someone you trust.")}
                      </p>
                    </div>
                    <div className="sos-detail-action">
                      {!hasContactConsent ? (
                        <Button
                          variant="secondary"
                          loading={setupBusy === "trusted_contact_sharing"}
                          onClick={() => void enableConsent("trusted_contact_sharing")}
                        >
                          {tr("Allow")}
                        </Button>
                      ) : (
                        <Go page="contacts" variant="quiet">
                          {confirmedContacts.length > 0 ? tr("Manage") : tr("Add")}
                        </Go>
                      )}
                    </div>
                  </div>

                  <div className="sos-detail-row">
                    <span
                      className={`sos-detail-icon ${hasLocationConsent ? "ready" : "pending"}`}
                      aria-hidden="true"
                    >
                      <Icon
                        name={hasLocationConsent ? "check" : "locate"}
                        width="16"
                        height="16"
                      />
                    </span>
                    <div className="sos-detail-copy">
                      <strong>{tr("Live location")}</strong>
                      <p>
                        {hasLocationConsent
                          ? tr("Your GPS location attaches automatically so contacts can find you.")
                          : tr("Optional · Allow live location so alerts include where you are.")}
                      </p>
                    </div>
                    <div className="sos-detail-action">
                      {hasLocationConsent ? (
                        <span className="sos-detail-state">{tr("On")}</span>
                      ) : (
                        <Button
                          variant="secondary"
                          loading={setupBusy === "live_location_sharing"}
                          onClick={() => void enableConsent("live_location_sharing")}
                        >
                          {tr("Allow")}
                        </Button>
                      )}
                    </div>
                  </div>

                  {mode === "sos" ? (
                    hasAudioConsent ? (
                      <label className="sos-detail-row sos-detail-toggle">
                        <span className="sos-detail-icon ready" aria-hidden="true">
                          <Icon name="mic" width="16" height="16" />
                        </span>
                        <div className="sos-detail-copy">
                          <strong>{tr("Record voice evidence when SOS triggers")}</strong>
                          <p>
                            {tr(
                              "Captures up to 2 minutes of encrypted foreground audio while this screen stays open, saving private audio evidence you can keep for safety or reporting.",
                            )}
                          </p>
                        </div>
                        <div className="sos-detail-action">
                          <input
                            type="checkbox"
                            className="sos-detail-checkbox"
                            checked={autoRecordEnabled}
                            onChange={(e) => setAutoRecordEnabled(e.target.checked)}
                          />
                        </div>
                      </label>
                    ) : (
                      <div className="sos-detail-row">
                        <span className="sos-detail-icon pending" aria-hidden="true">
                          <Icon name="mic" width="16" height="16" />
                        </span>
                        <div className="sos-detail-copy">
                          <strong>{tr("Voice evidence recording")}</strong>
                          <p>
                            {tr(
                              "Optional · Allow encrypted foreground microphone recording (up to 2 min) when SOS triggers so you have private audio evidence if needed.",
                            )}
                          </p>
                        </div>
                        <div className="sos-detail-action">
                          <Button
                            variant="secondary"
                            loading={setupBusy === audioPurpose}
                            onClick={() => void enableConsent(audioPurpose)}
                          >
                            {tr("Allow")}
                          </Button>
                        </div>
                      </div>
                    )
                  ) : (
                    <div className="sos-detail-row">
                      <span className="sos-detail-icon ready" aria-hidden="true">
                        <Icon name="mic" width="16" height="16" />
                      </span>
                      <div className="sos-detail-copy">
                        <strong>{tr("Automatic voice evidence")}</strong>
                        <p>
                          {tr(
                            "Records up to 2 minutes of encrypted foreground audio silently behind the My Cycle screen as private evidence.",
                          )}
                        </p>
                      </div>
                      <div className="sos-detail-action">
                        <span className="sos-detail-state">{tr("Automatic")}</span>
                      </div>
                    </div>
                  )}
                </div>
              </div>

              <details className="sos-more-options">
                <summary>{tr("Optional note, helpline 7711 & settings")}</summary>
                <div className="sos-more-body">
                  {mode === "sos" && (
                    <div className="sos-helpline-strip">
                      <div className="sos-helpline-copy">
                        <span className="sos-helpline-badge" aria-hidden="true">
                          <Icon name="phone" width="16" height="16" />
                        </span>
                        <div>
                          <strong>{tr("24-hour GBV Helpline · 7711")}</strong>
                          <p className="field-hint">
                            {tr("Call directly when it is safe to speak.")}
                          </p>
                        </div>
                      </div>
                      <a className="button button-secondary" href="tel:7711">
                        {tr("Call 7711")}
                      </a>
                    </div>
                  )}

                  <label className="field">
                    {tr("Optional note for trusted contacts")}
                    <input
                      className="input"
                      maxLength={500}
                      value={triggerNote}
                      onChange={(e) => setTriggerNote(e.target.value)}
                      placeholder={tr("Brief context (optional)")}
                    />
                  </label>

                  <div className="action-row">
                    <Go page="sos-settings">{tr("SOS & Duress settings")}</Go>
                    <Go page="contacts">{tr("Emergency contacts")}</Go>
                  </div>
                </div>
              </details>
            </Card>
          )}
        </>
      )}

      {!userIsGuest && mode === "sos" && !activeSosEvent && incomingAlerts.length > 0 && (
        <Card>
          <h2>{tr("Trusted contact alerts")}</h2>
          {incomingAlerts.map((alert) => {
            const accepted = alert.delivery_status === "acknowledged";
            const share = alert.location_session_id
              ? incomingShares.find((s) => s.id === alert.location_session_id)
              : undefined;
            const hasCoords = share?.last_lat != null && share?.last_lng != null;
            const isExpanded = accepted && expandedAlertId === alert.delivery_id;
            const pins = hasCoords
              ? [
                  {
                    id: alert.safety_event_id,
                    lat: share.last_lat!,
                    lng: share.last_lng!,
                    label: `@${alert.sender_handle}`,
                    kind: "person" as const,
                  },
                  ...(alertViewerCoords
                    ? [
                        {
                          id: "you",
                          lat: alertViewerCoords.lat,
                          lng: alertViewerCoords.lng,
                          label: tr("You"),
                          kind: "you" as const,
                        },
                      ]
                    : []),
                ]
              : [];
            return (
              <div key={alert.delivery_id} className="reply-item">
                <p>
                  <strong>@{alert.sender_handle}</strong> · {tr("Needs urgent support")}
                </p>
                <div className="action-row">
                  {!accepted ? (
                    <Button
                      variant="primary"
                      disabled={busy}
                      onClick={async () => {
                        setBusy(true);
                        try {
                          await apiClient.safety.acknowledge(alert.safety_event_id);
                          await loadAll();
                          setExpandedAlertId(alert.delivery_id);
                          setAlertRoute(null);
                        } catch (err) {
                          setActionError(
                            err instanceof ApiError ? tr.label(err.code) : tr("Could not acknowledge."),
                          );
                        } finally {
                          setBusy(false);
                        }
                      }}
                    >
                      {tr("Accept SOS & view location")}
                    </Button>
                  ) : (
                    <>
                      {alert.location_session_id && (
                        <Button
                          variant="secondary"
                          onClick={() => {
                            setExpandedAlertId(isExpanded ? null : alert.delivery_id);
                            setAlertRoute(null);
                          }}
                        >
                          {isExpanded ? tr("Hide location") : tr("View live location")}
                        </Button>
                      )}
                      <Button
                        variant="quiet"
                        disabled={busy}
                        onClick={() => void loadAll()}
                      >
                        {tr("Refresh location")}
                      </Button>
                    </>
                  )}
                </div>
                {accepted && !alert.location_session_id && (
                  <p className="field-hint">
                    {tr("Sender did not attach live GPS to this alert.")}
                  </p>
                )}
                {isExpanded && (
                  <div className="sos-alert-location-box">
                    {hasCoords && share ? (
                      <>
                        <p className="field-hint">
                          {share.last_ping_at
                            ? `${tr("Last GPS update")}: ${new Date(share.last_ping_at).toLocaleTimeString(tr.locale)}`
                            : tr("Live SOS location")}
                        </p>
                        <LiveMap
                          center={{ lat: share.last_lat!, lng: share.last_lng! }}
                          pins={pins}
                          selectedId={alert.safety_event_id}
                          routePoints={alertRoute?.geometry ?? null}
                          routeDashed={Boolean(alertRoute?.fallback)}
                          legend={["person", "you"]}
                        />
                        <div className="action-row">
                          <Button
                            variant="secondary"
                            loading={alertRouteBusy}
                            onClick={() => void showDirectionsToSender(share.last_lat!, share.last_lng!)}
                          >
                            {tr("Show directions inside Adey")}
                          </Button>
                          {alertRoute && (
                            <span className="field-hint">
                              {`${(alertRoute.distanceMeters / 1000).toLocaleString(tr.locale, { maximumFractionDigits: 1 })} ${tr("km")} · ${Math.max(1, Math.round(alertRoute.durationSeconds / 60))} ${tr("min")}`}
                            </span>
                          )}
                        </div>
                      </>
                    ) : (
                      <p className="field-hint">
                        {tr("Live SOS location session active; waiting for sender's GPS update.")}
                      </p>
                    )}
                  </div>
                )}
              </div>
            );
          })}
        </Card>
      )}

      {!userIsGuest && mode === "sos" && !activeSosEvent && nearbyEligible && (
        <Card>
          <h2>{tr("Nearby community responder")}</h2>
          <p className="field-hint">
            {tr(
              "Opt in for 30 minutes to receive voluntary nearby SOS alerts within ~1 km. Only a ~300 m coarse area grid is stored—never your exact address. All incoming nearby notifications are camouflaged as cycle reminders to protect your safety too.",
            )}
          </p>
          <div className="action-row">
            <Button
              variant={nearbyPresence?.is_available ? "secondary" : "primary"}
              disabled={busy}
              onClick={() => {
                if (nearbyPresence?.is_available) {
                  void turnOffNearbyAvailability();
                } else {
                  setShowNearbyModal(true);
                }
              }}
            >
              {nearbyPresence?.is_available
                ? tr("Turn off nearby availability")
                : tr("Available nearby (30 min)")}
            </Button>
          </div>
          {nearbyAlerts.map((alert) => {
            const revealed = revealedNearbyIds.includes(alert.delivery_id);
            const camoMessage =
              alert.camouflaged_notice ||
              tr("Your period might come today. Don't forget your pads!");
            return (
              <div key={alert.delivery_id} className="reply-item nearby-camo-card">
                <div className="support-detail-heading">
                  <p>
                    <strong>{tr("Cycle reminder")}</strong> · {camoMessage}
                  </p>
                  <Button
                    variant="quiet"
                    onClick={() =>
                      setRevealedNearbyIds((prev) =>
                        revealed
                          ? prev.filter((id) => id !== alert.delivery_id)
                          : [...prev, alert.delivery_id],
                      )
                    }
                  >
                    {revealed ? tr("Disguise again") : tr("Check alert")}
                  </Button>
                </div>
                {revealed && (
                  <div className="nearby-revealed-details">
                    <p>
                      {alert.sender_handle ? <strong>@{alert.sender_handle}</strong> : tr("Verified member")} ·{" "}
                      {tr.label(alert.distance_band)}
                    </p>
                    <div className="action-row">
                      {!alert.response_action ? (
                        <>
                          <Button
                            variant="primary"
                            disabled={busy}
                            onClick={async () => {
                              setBusy(true);
                              try {
                                const res = await apiClient.safety.respondNearby(
                                  alert.delivery_id,
                                  "checking_safely",
                                );
                                setNearbyAlerts((prev) =>
                                  prev.map((a) =>
                                    a.delivery_id === res.alert.delivery_id ? res.alert : a,
                                  ),
                                );
                              } finally {
                                setBusy(false);
                              }
                            }}
                          >
                            {tr("Checking safely")}
                          </Button>
                          <Button
                            variant="secondary"
                            disabled={busy}
                            onClick={async () => {
                              setBusy(true);
                              try {
                                const res = await apiClient.safety.respondNearby(
                                  alert.delivery_id,
                                  "calling_helpline",
                                );
                                setNearbyAlerts((prev) =>
                                  prev.map((a) =>
                                    a.delivery_id === res.alert.delivery_id ? res.alert : a,
                                  ),
                                );
                              } finally {
                                setBusy(false);
                              }
                            }}
                          >
                            {tr("Calling 7711")}
                          </Button>
                        </>
                      ) : (
                        <span className="status-pill">{tr.label(alert.response_action)}</span>
                      )}
                    </div>
                  </div>
                )}
              </div>
            );
          })}
        </Card>
      )}

      {showNearbyModal && (
        <div
          className="buddy-modal-backdrop"
          onClick={() => {
            if (!busy) setShowNearbyModal(false);
          }}
        >
          <div
            className="buddy-modal card"
            role="dialog"
            aria-modal="true"
            aria-labelledby="nearby-responder-modal-title"
            onClick={(e) => e.stopPropagation()}
          >
            <h2 id="nearby-responder-modal-title">
              {tr("Camouflaged alerts for Nearby Responders")}
            </h2>
            <p className="field-hint">
              {tr(
                "To keep both you and the person in danger safe if anyone glances at your phone, incoming nearby SOS notifications are always disguised as period reminders:",
              )}
            </p>
            <p className="status-pill">
              {tr("Your period might come today. Don't forget your pads!")}
            </p>
            <ul className="nearby-safety-list">
              <li>
                {tr(
                  "For 30 minutes, only a ~300 m coarse area grid is stored—never your exact home or street address.",
                )}
              </li>
              <li>
                {tr(
                  "When you safely open Adey's Emergency screen and tap Check alert, you will see the approximate distance band and can choose Checking safely or Calling 7711.",
                )}
              </li>
              <li>
                {tr(
                  "Community responders are volunteers, not police or emergency dispatch; only intervene if it is safe for you.",
                )}
              </li>
            </ul>
            <div className="action-row">
              <Button
                variant="primary"
                loading={busy}
                onClick={() => void confirmAndEnableNearby()}
              >
                {tr("I understand")}
              </Button>
              <Button
                variant="quiet"
                disabled={busy}
                onClick={() => setShowNearbyModal(false)}
              >
                {tr("Cancel")}
              </Button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}

function DuressCoverOverlay({
  busy,
  unlockError,
  onUnlock,
}: {
  busy: boolean;
  unlockError: string | null;
  onUnlock: (pin: string) => void;
}) {
  const tr = useUiTranslation();
  const [pinPromptOpen, setPinPromptOpen] = useState(false);
  const [pin, setPin] = useState("");

  useEffect(() => {
    const prevTitle = document.title;
    document.title = tr("My cycle");
    return () => {
      document.title = prevTitle;
    };
  }, [tr]);

  return (
    <div className="duress-cover-overlay" role="dialog" aria-label={tr("My cycle")}>
      <div className="period-cover">
        <header>
          <span aria-hidden="true">❀</span>
          <h1>{tr("My cycle")}</h1>
          <p>{tr("A moment to check in with your body.")}</p>
        </header>

        <section className="period-cover-card">
          <div className="cycle-orbit">
            <span aria-hidden="true">✳</span>
            <p>
              {tr("Your cycle,")}
              <br />
              {tr("at your pace.")}
            </p>
          </div>
          <h2>{tr("Keep a little space for yourself.")}</h2>
          <p>{tr("Choose a day to log your period.")}</p>

          {!pinPromptOpen ? (
            <Button onClick={() => setPinPromptOpen(true)}>{tr("Log period")}</Button>
          ) : (
            <div className="duress-unlock-box">
              {unlockError && <Alert>{unlockError}</Alert>}
              <form
                className="feature-form"
                onSubmit={(e) => {
                  e.preventDefault();
                  onUnlock(pin);
                }}
              >
                <label className="field">
                  {tr("Enter passcode")}
                  <input
                    className="input"
                    type="password"
                    inputMode="numeric"
                    minLength={4}
                    maxLength={12}
                    value={pin}
                    onChange={(e) => setPin(e.target.value)}
                    placeholder={tr("4–12 digit passcode")}
                    autoFocus
                  />
                </label>
                <div className="action-row">
                  <Button type="submit" loading={busy}>
                    {tr("Continue")}
                  </Button>
                  <Button
                    variant="quiet"
                    disabled={busy}
                    onClick={() => {
                      setPin("");
                      setPinPromptOpen(false);
                    }}
                  >
                    {tr("Cancel")}
                  </Button>
                </div>
              </form>
            </div>
          )}

          <small>{tr("No cycle or fertility prediction is provided.")}</small>
        </section>
      </div>
    </div>
  );
}

function IncidentFeature() {
  const tr = useUiTranslation();
  const [entries, setEntries] = useState<DiaryEntryItem[] | null>(null);
  const [modalOpen, setModalOpen] = useState(false);
  const [viewingEntry, setViewingEntry] = useState<DiaryEntryItem | null>(null);
  const [editing, setEditing] = useState<DiaryEntryItem | null>(null);
  const [query, setQuery] = useState("");
  const [filterCategory, setFilterCategory] = useState("all");
  const [filterPerson, setFilterPerson] = useState("all");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [diaryAudioConsent, setDiaryAudioConsent] = useState(false);
  const [exportPassword, setExportPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const loading = entries === null && !error;

  const loadEntries = useCallback(
    async (signal?: AbortSignal) => {
      try {
        const res = await apiClient.diary.list({ signal });
        if (!signal?.aborted) {
          setEntries(res.entries);
          setError(null);
        }
      } catch (err) {
        if (signal?.aborted) return;
        setError(
          err instanceof ApiError
            ? tr.label(err.code)
            : tr("Could not load incident diary."),
        );
      }
    },
    [tr],
  );

  useEffect(() => {
    const controller = new AbortController();
    queueMicrotask(() => {
      void loadEntries(controller.signal);
    });
    return () => controller.abort();
  }, [loadEntries]);

  useEffect(() => {
    if (!modalOpen && !viewingEntry) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !busy) {
        setModalOpen(false);
        setViewingEntry(null);
        setEditing(null);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [modalOpen, viewingEntry, busy]);

  const peopleOptions = useMemo(() => {
    const set = new Set<string>();
    for (const item of entries ?? []) {
      const p = item.person?.trim();
      if (p) set.add(p);
    }
    return Array.from(set).sort((a, b) => a.localeCompare(b));
  }, [entries]);

  const filteredEntries = useMemo(() => {
    const needle = query.trim().toLowerCase();
    return (entries ?? []).filter((entry) => {
      const cat = entry.category?.trim() || "other";
      const matchesCat = filterCategory === "all" || cat === filterCategory;
      const matchesPerson =
        filterPerson === "all" || (entry.person?.trim() ?? "") === filterPerson;
      const matchesQuery =
        !needle ||
        `${entry.title} ${entry.narrative} ${entry.person ?? ""} ${entry.relationship ?? ""} ${entry.location_text ?? ""} ${entry.witnesses ?? ""} ${entry.impact ?? ""} ${entry.next_steps ?? ""}`
          .toLowerCase()
          .includes(needle);
      return matchesCat && matchesPerson && matchesQuery;
    });
  }, [entries, filterCategory, filterPerson, query]);

  const patternCounts = useMemo(() => {
    const map = new Map<string, number>();
    for (const item of entries ?? []) {
      const key = item.category?.trim() || "other";
      map.set(key, (map.get(key) ?? 0) + 1);
    }
    return Array.from(map.entries()).sort((a, b) => b[1] - a[1]);
  }, [entries]);

  const repeatedPeople = useMemo(() => {
    const map = new Map<string, number>();
    for (const item of entries ?? []) {
      const p = item.person?.trim();
      if (p) map.set(p, (map.get(p) ?? 0) + 1);
    }
    return Array.from(map.entries())
      .filter(([, count]) => count >= 2)
      .sort((a, b) => b[1] - a[1]);
  }, [entries]);

  function openNewModal() {
    setEditing(null);
    setError(null);
    setModalOpen(true);
  }

  function openEditModal(entry: DiaryEntryItem) {
    setEditing(entry);
    setError(null);
    setModalOpen(true);
  }

  async function saveEntry(form: HTMLFormElement) {
    const fd = new FormData(form);
    const category = value(fd, "category") || "other";
    const dateRaw = value(fd, "occurred_date");
    const timeRaw = value(fd, "occurred_time") || "12:00";
    const incident_occurred_at = dateRaw
      ? new Date(`${dateRaw}T${timeRaw}`).toISOString()
      : null;
    const person = value(fd, "person") || null;
    const relationship = value(fd, "relationship") || null;
    const location_text = value(fd, "location_text") || null;
    const narrative = value(fd, "narrative");
    const witnesses = value(fd, "witnesses") || null;
    const impact = value(fd, "impact") || null;
    const next_steps = value(fd, "next_steps") || null;
    const snippet = narrative.replace(/\s+/g, " ").trim().slice(0, 72);
    const title =
      editing?.title?.trim() ||
      (person ? `${tr.label(category)} · ${person}` : `${tr.label(category)}: ${snippet}`);

    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const payload = {
        title,
        narrative,
        incident_occurred_at,
        location_text,
        category,
        person,
        relationship,
        witnesses,
        impact,
        next_steps,
        tags: editing?.tags ?? [],
      };
      if (editing) {
        const res = await apiClient.diary.update(editing.id, payload);
        setEntries((prev) =>
          (prev ?? []).map((item) => (item.id === editing.id ? res.entry : item)),
        );
        if (viewingEntry?.id === editing.id) setViewingEntry(res.entry);
        setEditing(null);
        setNotice(tr("Incident entry updated."));
      } else {
        const res = await apiClient.diary.create(payload);
        setEntries((prev) => [res.entry, ...(prev ?? [])]);
        setNotice(tr("Incident entry saved securely."));
      }
      form.reset();
      setModalOpen(false);
    } catch (err) {
      setError(
        err instanceof ApiError ? tr.label(err.code) : tr("Could not save incident entry."),
      );
    } finally {
      setBusy(false);
    }
  }

  async function deleteEntry(entryId: string) {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await apiClient.diary.remove(entryId);
      setEntries((prev) => (prev ?? []).filter((item) => item.id !== entryId));
      if (viewingEntry?.id === entryId) setViewingEntry(null);
      if (editing?.id === entryId) {
        setEditing(null);
        setModalOpen(false);
      }
      setNotice(tr("Entry deleted."));
    } catch (err) {
      setError(err instanceof ApiError ? tr.label(err.code) : tr("Could not delete entry."));
    } finally {
      setBusy(false);
    }
  }

  async function uploadEntryAudio(entryId: string, file: File | undefined) {
    if (!file) return;
    setBusy(true);
    setError(null);
    setDiaryAudioConsent(false);
    try {
      const res = await apiClient.diary.uploadAudio(entryId, file, file.name || "audio.webm");
      setEntries((prev) =>
        (prev ?? []).map((item) => (item.id === entryId ? res.entry : item)),
      );
      if (viewingEntry?.id === entryId) setViewingEntry(res.entry);
      setNotice(tr("Encrypted diary audio attached."));
    } catch (err) {
      if (err instanceof ApiError && err.code === "consent_required") {
        setDiaryAudioConsent(true);
      } else {
        setError(err instanceof ApiError ? tr.label(err.code) : tr("Audio upload failed."));
      }
    } finally {
      setBusy(false);
    }
  }

  async function grantDiaryAudioConsent() {
    setBusy(true);
    setError(null);
    try {
      await apiClient.consents.set("incident_diary_audio", true);
      setDiaryAudioConsent(false);
      setNotice(tr("Diary audio consent saved. Select the audio file again to upload."));
    } catch (err) {
      setError(err instanceof ApiError ? tr.label(err.code) : tr("Could not save consent."));
    } finally {
      setBusy(false);
    }
  }

  async function exportDiary(e?: React.FormEvent) {
    e?.preventDefault();
    if (!exportPassword.trim()) {
      setError(tr("Enter your current password to export diary entries."));
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const stepUp = await apiClient.auth.requestStepUp(exportPassword);
      const res = await apiClient.diary.exportAll({ stepUpToken: stepUp.stepUpToken });
      download(
        "adey-incident-diary.json",
        JSON.stringify(res.exportData, null, 2),
        "application/json",
      );
      setExportPassword("");
      setNotice(tr("Diary JSON report downloaded."));
    } catch (err) {
      setError(err instanceof ApiError ? tr.label(err.code) : tr("Export failed."));
    } finally {
      setBusy(false);
    }
  }

  const totalEntries = entries?.length ?? 0;
  const todayStr = new Date().toISOString().slice(0, 10);
  const editDateDefault = editing?.incident_occurred_at
    ? editing.incident_occurred_at.slice(0, 10)
    : todayStr;
  const editTimeDefault = editing?.incident_occurred_at
    ? editing.incident_occurred_at.slice(11, 16)
    : "";

  return (
    <>
      <Title
        title={tr("Incident diary")}
        description={tr(
          "Keep a private, encrypted timeline of what happened and spot repeated patterns over time.",
        )}
      >
        <Button variant="primary" onClick={openNewModal}>
          {tr("Log an incident")}
        </Button>
      </Title>
      <Notice>
        {tr(
          "Entries are encrypted in your account for personal recordkeeping and are not a substitute for formal legal advice.",
        )}
      </Notice>
      {error && <Alert>{error}</Alert>}
      {notice && (
        <p className="status-pill" role="status">
          {notice}
        </p>
      )}
      {diaryAudioConsent && (
        <Card>
          <h2>{tr("Consent required")}</h2>
          <p>{tr("Allow encrypted audio attachments on incident diary entries.")}</p>
          <Button
            variant="primary"
            loading={busy}
            onClick={() => void grantDiaryAudioConsent()}
          >
            {tr("Allow diary audio")}
          </Button>
        </Card>
      )}

      <Card>
        <div className="filter-row">
          <label className="field">
            {tr("Search logs")}
            <input
              className="input"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder={tr("Search by person, place, or notes…")}
            />
          </label>
          <label className="field">
            {tr("Category")}
            <select
              className="input"
              value={filterCategory}
              onChange={(e) => setFilterCategory(e.target.value)}
            >
              <option value="all">{tr("All categories")}</option>
              {DIARY_CATEGORIES.map((cat) => (
                <option key={cat} value={cat}>
                  {tr.label(cat)}
                </option>
              ))}
            </select>
          </label>
          {peopleOptions.length > 0 && (
            <label className="field">
              {tr("Person")}
              <select
                className="input"
                value={filterPerson}
                onChange={(e) => setFilterPerson(e.target.value)}
              >
                <option value="all">{tr("Anyone")}</option>
                {peopleOptions.map((p) => (
                  <option key={p} value={p}>
                    {p}
                  </option>
                ))}
              </select>
            </label>
          )}
        </div>
        {(query || filterCategory !== "all" || filterPerson !== "all") && (
          <div className="action-row">
            <Button
              variant="quiet"
              onClick={() => {
                setQuery("");
                setFilterCategory("all");
                setFilterPerson("all");
              }}
            >
              {tr("Clear filters")}
            </Button>
          </div>
        )}
      </Card>

      <div className="incident-grid">
        <div className="incident-logs-col">
          {loading ? (
            <Skeleton />
          ) : !entries?.length ? (
            <Empty>
              <p>{tr("No incident entries recorded yet.")}</p>
              <div className="action-row">
                <Button variant="primary" onClick={openNewModal}>
                  {tr("Log an incident")}
                </Button>
              </div>
            </Empty>
          ) : !filteredEntries.length ? (
            <Empty>
              <p>{tr("No logs match your filters.")}</p>
            </Empty>
          ) : (
            filteredEntries.map((entry) => {
              const dateLabel = new Date(
                entry.incident_occurred_at || entry.created_at,
              ).toLocaleDateString(tr.locale, {
                month: "short",
                day: "numeric",
                year: "numeric",
              });
              return (
                <button
                  key={entry.id}
                  type="button"
                  className="card card-interactive incident-summary-card"
                  onClick={() => setViewingEntry(entry)}
                >
                  <div className="incident-summary-top">
                    <span className="status-pill">
                      {tr.label(entry.category || "other")}
                    </span>
                    <small className="field-hint">{dateLabel}</small>
                  </div>
                  <div className="incident-summary-meta">
                    <span className="incident-private-label">
                      {entry.has_audio
                        ? tr("Saved entry · Voice note attached")
                        : tr("Saved private entry")}
                    </span>
                    <span className="incident-open-hint">{tr("Tap to open")}</span>
                  </div>
                </button>
              );
            })
          )}
        </div>

        <div className="incident-side-col">
          <Card>
            <h2>{tr("Repeated patterns")}</h2>
            {!patternCounts.length ? (
              <p className="field-hint">
                {tr("Patterns across categories and people will appear here as you log entries.")}
              </p>
            ) : (
              <div className="pattern-bars">
                {patternCounts.map(([category, count]) => (
                  <div key={category}>
                    <span>{tr.label(category)}</span>
                    <meter min={0} max={Math.max(1, totalEntries)} value={count} />
                    <strong>{count}</strong>
                  </div>
                ))}
              </div>
            )}
            {repeatedPeople.length > 0 && (
              <div className="incident-people-patterns">
                <h3>{tr("Repeatedly mentioned")}</h3>
                {repeatedPeople.map(([person, count]) => (
                  <p key={person} className="field-hint">
                    <strong>{person}</strong> · {count} {tr("entries")}
                  </p>
                ))}
              </div>
            )}
          </Card>

          <Card>
            <h2>{tr("Export evidence")}</h2>
            <p className="field-hint">
              {tr("Download a private copy of your logged entries.")}
            </p>
            <form className="feature-form" onSubmit={(e) => void exportDiary(e)}>
              <label className="field">
                {tr("Current password to unlock export")}
                <input
                  className="input"
                  type="password"
                  autoComplete="current-password"
                  required
                  value={exportPassword}
                  onChange={(e) => setExportPassword(e.target.value)}
                />
              </label>
              <div className="action-row">
                <Button type="submit" variant="secondary" disabled={busy || !exportPassword.trim()}>
                  {tr("Export diary JSON")}
                </Button>
              </div>
            </form>
          </Card>
        </div>
      </div>

      {viewingEntry && (
        <div
          className="buddy-modal-backdrop"
          onClick={() => {
            if (!busy) setViewingEntry(null);
          }}
        >
          <div
            className="buddy-modal card"
            role="dialog"
            aria-modal="true"
            aria-labelledby="incident-detail-modal-title"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="support-detail-heading">
              <span className="status-pill">
                {tr.label(viewingEntry.category || "other")}
              </span>
              <Button
                variant="quiet"
                disabled={busy}
                onClick={() => setViewingEntry(null)}
              >
                {tr("Close")}
              </Button>
            </div>
            <h2 id="incident-detail-modal-title" className="incident-modal-heading">
              {viewingEntry.title}
            </h2>
            <p className="field-hint">
              {viewingEntry.incident_occurred_at
                ? new Date(viewingEntry.incident_occurred_at).toLocaleString(tr.locale)
                : new Date(viewingEntry.created_at).toLocaleString(tr.locale)}
              {viewingEntry.location_text ? ` · ${viewingEntry.location_text}` : ""}
              {viewingEntry.person ? ` · ${viewingEntry.person}` : ""}
              {viewingEntry.relationship ? ` (${viewingEntry.relationship})` : ""}
            </p>
            <div className="incident-modal-body">
              <p className="preserve-lines">{viewingEntry.narrative}</p>
            </div>
            {(viewingEntry.witnesses || viewingEntry.impact || viewingEntry.next_steps) && (
              <div className="incident-extra-notes">
                {viewingEntry.witnesses && (
                  <p className="field-hint">
                    <strong>{tr("Witnesses")}:</strong> {viewingEntry.witnesses}
                  </p>
                )}
                {viewingEntry.impact && (
                  <p className="field-hint">
                    <strong>{tr("Impact")}:</strong> {viewingEntry.impact}
                  </p>
                )}
                {viewingEntry.next_steps && (
                  <p className="field-hint">
                    <strong>{tr("Next steps")}:</strong> {viewingEntry.next_steps}
                  </p>
                )}
              </div>
            )}
            <div className="action-row">
              <Button
                variant="secondary"
                onClick={() => {
                  const target = viewingEntry;
                  setViewingEntry(null);
                  openEditModal(target);
                }}
              >
                {tr("Edit")}
              </Button>
              {viewingEntry.has_audio && (
                <a
                  className="btn-link"
                  href={`/api/diary/${encodeURIComponent(viewingEntry.id)}/audio`}
                >
                  {tr("Download audio")}
                </a>
              )}
              <label className="btn-link">
                {viewingEntry.has_audio ? tr("Replace audio") : tr("Attach audio")}
                <input
                  type="file"
                  accept="audio/*"
                  hidden
                  disabled={busy}
                  onChange={(e) => {
                    const file = e.target.files?.[0];
                    e.target.value = "";
                    void uploadEntryAudio(viewingEntry.id, file);
                  }}
                />
              </label>
              <Button
                variant="quiet"
                disabled={busy}
                onClick={() => void deleteEntry(viewingEntry.id)}
              >
                {tr("Delete")}
              </Button>
            </div>
          </div>
        </div>
      )}

      {modalOpen && (
        <div
          className="buddy-modal-backdrop"
          onClick={() => {
            if (!busy) {
              setModalOpen(false);
              setEditing(null);
            }
          }}
        >
          <div
            className="buddy-modal card"
            role="dialog"
            aria-modal="true"
            aria-labelledby="incident-modal-title"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="support-detail-heading">
              <h2 id="incident-modal-title">
                {editing ? tr("Edit incident entry") : tr("Log an incident")}
              </h2>
              <Button
                variant="quiet"
                disabled={busy}
                onClick={() => {
                  setModalOpen(false);
                  setEditing(null);
                }}
              >
                {tr("Close")}
              </Button>
            </div>
            <form
              key={editing?.id ?? "new"}
              className="feature-form"
              onSubmit={(e) => {
                e.preventDefault();
                void saveEntry(e.currentTarget);
              }}
            >
              <fieldset disabled={busy}>
                <div className="filter-row">
                  <label className="field">
                    {tr("Date")}
                    <input
                      className="input"
                      name="occurred_date"
                      type="date"
                      defaultValue={editDateDefault}
                      required
                    />
                  </label>
                  <label className="field">
                    {tr("Time (optional)")}
                    <input
                      className="input"
                      name="occurred_time"
                      type="time"
                      defaultValue={editTimeDefault}
                    />
                  </label>
                </div>
                <label className="field">
                  {tr("Category")}
                  <select
                    className="input"
                    name="category"
                    defaultValue={editing?.category ?? "emotional"}
                  >
                    {DIARY_CATEGORIES.map((cat) => (
                      <option key={cat} value={cat}>
                        {tr.label(cat)}
                      </option>
                    ))}
                  </select>
                </label>
                <div className="filter-row">
                  <Field
                    name="person"
                    label={tr("Person involved")}
                    value={editing?.person ?? ""}
                    maxLength={120}
                  />
                  <Field
                    name="relationship"
                    label={tr("Relationship")}
                    value={editing?.relationship ?? ""}
                    maxLength={120}
                  />
                </div>
                <Field
                  name="location_text"
                  label={tr("Place")}
                  value={editing?.location_text ?? ""}
                  maxLength={300}
                />
                <label className="field">
                  {tr("Notes — what happened")}
                  <textarea
                    className="input"
                    name="narrative"
                    required
                    maxLength={20000}
                    rows={4}
                    defaultValue={editing?.narrative ?? ""}
                  />
                </label>
                <details className="incident-optional-group">
                  <summary>{tr("Optional details (witnesses, impact, next steps)")}</summary>
                  <div className="incident-optional-fields">
                    <Field
                      name="witnesses"
                      label={tr("Witnesses")}
                      value={editing?.witnesses ?? ""}
                      maxLength={300}
                    />
                    <Field
                      name="impact"
                      label={tr("Impact")}
                      value={editing?.impact ?? ""}
                      maxLength={500}
                    />
                    <Field
                      name="next_steps"
                      label={tr("Next steps")}
                      value={editing?.next_steps ?? ""}
                      maxLength={500}
                    />
                  </div>
                </details>
                <div className="action-row">
                  <Button type="submit" variant="primary" loading={busy}>
                    {editing ? tr("Update entry") : tr("Save entry")}
                  </Button>
                  <Button
                    variant="quiet"
                    disabled={busy}
                    onClick={() => {
                      setModalOpen(false);
                      setEditing(null);
                    }}
                  >
                    {tr("Cancel")}
                  </Button>
                </div>
              </fieldset>
            </form>
          </div>
        </div>
      )}
    </>
  );
}
