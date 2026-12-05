"use client";
import { useLanguage, useUiTranslation } from "@/context/LocaleContext";
import { useCallback, useEffect, useState } from "react";
import { useAuth } from "@/context/AuthContext";
import { ApiError, apiClient } from "@/lib/api-client";
import {
  checkMicrophoneReady,
  DEFAULT_DURESS_PHRASE,
  DEFAULT_SOS_PHRASE,
} from "@/lib/voice-guard";
import { languages } from "@/lib/prototype-content";
import { saveLanguagePreference } from "@/lib/language-preference";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Alert } from "@/components/ui/alert";
import { Skeleton } from "@/components/ui/skeleton";
import { useFeatures } from "./feature-provider";
import {
  Act,
  download,
  Empty,
  FeatureForm,
  Field,
  Go,
  Notice,
  Title,
  useTask,
  value,
} from "./shared";
import type {
  ConsentPurposeItem,
  ResourceItem,
  ServiceListingItem,
  SupportedLanguage,
} from "@/types/phase2";
import type { TrustedContactItem } from "@/types/phase4";
import type { VerificationApplicationItem } from "@/types/phase5";
import {
  OrganizationApplicationForm,
  OrganizationApplicationsCard,
} from "./institution-workspace";

const CONSENT_TO_PERMISSION_KEY: Record<
  string,
  "storage" | "location" | "microphone" | "speech" | "sharing" | "statistics" | undefined
> = {
  location_discovery: "location",
  live_location_sharing: "sharing",
  sos_audio_recording: "microphone",
  duress_audio_recording: "microphone",
  incident_diary_audio: "storage",
  aggregate_analytics: "statistics",
};

function PermissionsSection() {
  const tr = useUiTranslation();
  const language = useLanguage();
  const { data, t, act } = useFeatures();
  const [items, setItems] = useState<ConsentPurposeItem[] | null>(null);
  const [busyPurpose, setBusyPurpose] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const loading = items === null && !error;

  useEffect(() => {
    const controller = new AbortController();
    apiClient.consents
      .list({ lang: language, signal: controller.signal })
      .then((res) => {
        if (!controller.signal.aborted) {
          setError(null);
          setItems(res.items);
        }
      })
      .catch(() => {
        if (!controller.signal.aborted) setError("Permissions could not be loaded.");
      });
    return () => controller.abort();
  }, [language]);

  async function toggle(item: ConsentPurposeItem) {
    setBusyPurpose(item.purpose);
    setError(null);
    setNotice(null);
    const nextEnabled = !item.granted;
    try {
      const res = await apiClient.consents.set(item.purpose, nextEnabled, item.policy_version, {
        lang: language,
      });
      setItems((prev) =>
        prev
          ? prev.map((entry) =>
              entry.purpose === item.purpose
                ? {
                    ...entry,
                    granted: nextEnabled,
                    granted_at: nextEnabled ? new Date().toISOString() : entry.granted_at,
                    withdrawn_at: nextEnabled ? null : new Date().toISOString(),
                  }
                : entry,
            )
          : prev,
      );
      if (res.retentionExplanation) {
        setNotice(`${item.title}: ${res.retentionExplanation}`);
      }
      const mapped = CONSENT_TO_PERMISSION_KEY[item.purpose];
      if (mapped && data && data.permissions[mapped] !== nextEnabled) {
        void act({ type: "permission", key: mapped, enabled: nextEnabled });
      }
    } catch {
      setError("Permissions could not be updated.");
    } finally {
      setBusyPurpose(null);
    }
  }

  return (
    <>
      <Title
        title={t("permissions")}
        description={tr(
          "Each consent choice is independent and can be granted or withdrawn at any time.",
        )}
      />
      <Notice>
        {tr(
          "These choices are saved to your account or guest session. Location, microphone, and speech still require your browser permission when used.",
        )}
      </Notice>
      {error && <Alert>{tr(error)}</Alert>}
      {notice && <Notice>{notice}</Notice>}
      {loading && !items ? (
        <Skeleton label={tr("Loading your space…")} />
      ) : (
        <div className="settings-list">
          {(items ?? []).map((item) => (
            <Card key={item.purpose}>
              <div className="section-row">
                <div>
                  <h2>{item.title}</h2>
                  <p>{item.description}</p>
                  <p className="field-hint">
                    {item.granted ? tr("Allowed") : tr("Not allowed")} ·{" "}
                    {tr("Version")}: {item.policy_version}
                  </p>
                  <p className="field-hint">
                    {tr("Retention if withdrawn:")} {item.retention_on_withdrawal}
                  </p>
                </div>
                <Button
                  variant={item.granted ? "secondary" : "primary"}
                  loading={busyPurpose === item.purpose}
                  disabled={busyPurpose !== null}
                  onClick={() => void toggle(item)}
                >
                  {item.granted ? tr("Withdraw") : tr("Allow")}
                </Button>
              </div>
            </Card>
          ))}
          {data && (
            <Card>
              <div className="section-row">
                <div>
                  <h2>{tr("Use browser speech tools (may use the browser’s speech provider)")}</h2>
                  <p>
                    {data.permissions.speech ? tr("Allowed") : tr("Not allowed")}
                  </p>
                </div>
                <Act
                  command={{
                    type: "permission",
                    key: "speech",
                    enabled: !data.permissions.speech,
                  }}
                >
                  {data.permissions.speech ? tr("Withdraw") : tr("Allow")}
                </Act>
              </div>
            </Card>
          )}
        </div>
      )}
    </>
  );
}

function LanguagesSection() {
  const tr = useUiTranslation();
  const { data, t, act } = useFeatures();
  const { refresh } = useAuth();
  const [busyLang, setBusyLang] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function chooseLanguage(code: SupportedLanguage) {
    saveLanguagePreference(code);
    setBusyLang(code);
    setError(null);
    try {
      await apiClient.preferences.update({ language: code });
      await act({ type: "language", value: code });
      await refresh();
    } catch {
      setError("Language saved on this device. We couldn’t sync it to your account yet.");
    } finally {
      setBusyLang(null);
    }
  }

  return (
    <>
      <Title title={t("languages")} description={t("languageNote")} />
      {error && <Alert>{tr(error)}</Alert>}
      <div className="language-grid">
        {languages.map((l) => {
          const selected = data?.language === l.code;
          const isSaving = busyLang === l.code;
          return (
            <button
              key={l.code}
              type="button"
              className={`card card-interactive language-card-btn${selected ? " selected" : ""}`}
              aria-pressed={selected}
              disabled={busyLang !== null}
              onClick={() => void chooseLanguage(l.code as SupportedLanguage)}
            >
              <h2 lang={l.code}>{l.name}</h2>
              <span className="status-pill">
                {isSaving
                  ? tr("Saving…")
                  : selected
                    ? tr("Selected")
                    : tr("Choose language")}
              </span>
            </button>
          );
        })}
      </div>
    </>
  );
}

function CircleNotificationsSection() {
  const tr = useUiTranslation();
  const language = useLanguage();
  const { user } = useAuth();
  const { t } = useFeatures();
  const userIsGuest = user?.isGuest ?? false;
  const [responderConsent, setResponderConsent] = useState<ConsentPurposeItem | null>(null);
  const [loading, setLoading] = useState(!userIsGuest);
  const [busy, setBusy] = useState(false);
  const [notifPerm, setNotifPerm] = useState<string>(() =>
    typeof window !== "undefined" && "Notification" in window
      ? Notification.permission
      : "unsupported",
  );
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    if (userIsGuest) return;
    const controller = new AbortController();
    apiClient.consents
      .list({ lang: language, signal: controller.signal })
      .then((res) => {
        if (controller.signal.aborted) return;
        const found =
          res.items.find((item) => item.purpose === "nearby_sos_responder") ?? null;
        setResponderConsent(found);
        setLoading(false);
        setError(null);
      })
      .catch(() => {
        if (!controller.signal.aborted) {
          setLoading(false);
          setError("Notification settings could not be loaded.");
        }
      });
    return () => controller.abort();
  }, [language, userIsGuest]);

  async function toggleSosAlerts() {
    if (!responderConsent && userIsGuest) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    const nextEnabled = !(responderConsent?.granted ?? false);
    try {
      const res = await apiClient.consents.set(
        "nearby_sos_responder",
        nextEnabled,
        responderConsent?.policy_version,
        { lang: language },
      );
      setResponderConsent((prev) =>
        prev
          ? {
              ...prev,
              granted: nextEnabled,
              granted_at: nextEnabled ? new Date().toISOString() : prev.granted_at,
              withdrawn_at: nextEnabled ? null : new Date().toISOString(),
            }
          : {
              purpose: "nearby_sos_responder",
              title: tr("Opt-In Nearby SOS Community Responder"),
              description: "",
              policy_version: "2026-12-v1",
              retention_on_withdrawal: res.retentionExplanation ?? "",
              granted: nextEnabled,
              granted_at: nextEnabled ? new Date().toISOString() : null,
              withdrawn_at: nextEnabled ? null : new Date().toISOString(),
            },
      );
      if (
        nextEnabled &&
        typeof window !== "undefined" &&
        "Notification" in window &&
        Notification.permission === "default"
      ) {
        const perm = await Notification.requestPermission();
        setNotifPerm(perm);
      }
      setNotice(
        nextEnabled
          ? tr("Nearby SOS responder alerts enabled. Incoming alerts stay camouflaged as cycle reminders.")
          : res.retentionExplanation || tr("Nearby SOS responder alerts turned off."),
      );
    } catch {
      setError("Notification settings could not be updated.");
    } finally {
      setBusy(false);
    }
  }

  async function requestBrowserAlerts() {
    if (typeof window === "undefined" || !("Notification" in window)) return;
    const perm = await Notification.requestPermission();
    setNotifPerm(perm);
  }

  const alertsAllowed = Boolean(responderConsent?.granted);

  return (
    <>
      <Title title={t("notifications")} />
      <Notice>
        {tr(
          "Adey does not send notifications for routine posts or circle updates. Notifications are only sent if you allow being alerted as a nearby responder during an SOS.",
        )}
      </Notice>
      {error && <Alert>{tr(error)}</Alert>}
      {notice && (
        <p className="status-pill" role="status">
          {notice}
        </p>
      )}
      {userIsGuest ? (
        <Card>
          <h2>{tr("Nearby SOS alerts")}</h2>
          <p className="field-hint">
            {tr("Sign in with a registered Adey account to opt in to camouflaged nearby SOS responder alerts.")}
          </p>
          <Go page="emergency">{tr("Open Emergency SOS")}</Go>
        </Card>
      ) : loading ? (
        <Skeleton label={tr("Loading your space…")} />
      ) : (
        <Card>
          <div className="section-row">
            <div>
              <h2>{tr("Nearby SOS responder alerts")}</h2>
              <p className="field-hint">
                {alertsAllowed
                  ? tr("Allowed · You may receive camouflaged alerts when you turn on 30-minute nearby availability on the SOS screen.")
                  : tr("Off · You will not receive nearby SOS responder alerts.")}
              </p>
            </div>
            <Button
              variant={alertsAllowed ? "secondary" : "primary"}
              loading={busy}
              onClick={() => void toggleSosAlerts()}
            >
              {alertsAllowed
                ? tr("Turn off SOS alerts")
                : tr("Allow alerts during SOS")}
            </Button>
          </div>
          <div className="action-row">
            {notifPerm === "default" && alertsAllowed && (
              <Button variant="secondary" onClick={() => void requestBrowserAlerts()}>
                {tr("Allow browser notifications")}
              </Button>
            )}
            {notifPerm === "denied" && alertsAllowed && (
              <p className="field-hint">
                {tr("Browser notifications are blocked in site settings; you can still see incoming alerts on the Emergency SOS screen.")}
              </p>
            )}
            <Go page="emergency">{tr("Open Emergency SOS")}</Go>
          </div>
        </Card>
      )}
      <Card>
        <h2>{tr("Camouflaged alerts for Nearby Responders")}</h2>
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
      </Card>
    </>
  );
}

function TrustedContactsSection() {
  const tr = useUiTranslation();
  const [contacts, setContacts] = useState<TrustedContactItem[] | null>(null);
  const [channel, setChannel] = useState<"sms" | "in_app">("sms");
  const [error, setError] = useState<string | null>(null);
  const [needsConsent, setNeedsConsent] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [confirmCodes, setConfirmCodes] = useState<Record<string, string>>({});
  const loading = contacts === null && !error && !needsConsent;

  const loadContacts = useCallback(async (signal?: AbortSignal) => {
    try {
      const res = await apiClient.contacts.list({ signal });
      if (!signal?.aborted) {
        setContacts(res.contacts);
        setError(null);
        setNeedsConsent(false);
      }
    } catch (err) {
      if (signal?.aborted) return;
      if (err instanceof ApiError && err.code === "consent_required") {
        setNeedsConsent(true);
        setContacts([]);
        return;
      }
      setError(
        err instanceof ApiError
          ? tr.label(err.code)
          : tr("Could not reach the server. Please try again."),
      );
    }
  }, [tr]);

  useEffect(() => {
    const controller = new AbortController();
    queueMicrotask(() => {
      void loadContacts(controller.signal);
    });
    return () => controller.abort();
  }, [loadContacts]);

  async function grantConsent() {
    setBusy(true);
    setError(null);
    try {
      await apiClient.consents.set("trusted_contact_sharing", true);
      setNeedsConsent(false);
      setNotice(tr("Trusted contact sharing consent saved."));
      await loadContacts();
    } catch (err) {
      setError(err instanceof ApiError ? tr.label(err.code) : tr("Could not reach the server. Please try again."));
    } finally {
      setBusy(false);
    }
  }

  async function addContact(form: HTMLFormElement) {
    const fd = new FormData(form);
    const displayName = value(fd, "displayName");
    const relationshipLabel = value(fd, "relationshipLabel");
    const phone = value(fd, "phone");
    const targetProfileId = value(fd, "targetProfileId");
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const res = await apiClient.contacts.create({
        displayName,
        ...(relationshipLabel ? { relationshipLabel } : {}),
        contactChannel: channel,
        ...(channel === "sms" ? { phone } : { targetProfileId }),
      });
      setContacts((prev) => [res.contact, ...(prev ?? [])]);
      if (res.contact.simulated_confirmation_code) {
        setConfirmCodes((prev) => ({
          ...prev,
          [res.contact.id]: res.contact.simulated_confirmation_code ?? "",
        }));
        setNotice(
          `${tr("Contact invited. Demo confirmation code:")} ${res.contact.simulated_confirmation_code}`,
        );
      } else {
        setNotice(tr("Trusted contact invitation sent."));
      }
      form.reset();
    } catch (err) {
      if (err instanceof ApiError && err.code === "consent_required") {
        setNeedsConsent(true);
      } else {
        setError(err instanceof ApiError ? tr.label(err.code) : tr("Could not reach the server. Please try again."));
      }
    } finally {
      setBusy(false);
    }
  }

  async function confirmContact(contact: TrustedContactItem) {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const code = confirmCodes[contact.id]?.trim();
      const res = await apiClient.contacts.confirm(contact.id, code || undefined);
      setContacts((prev) =>
        (prev ?? []).map((item) => (item.id === contact.id ? res.contact : item)),
      );
      setNotice(tr("Trusted contact confirmed."));
    } catch (err) {
      setError(err instanceof ApiError ? tr.label(err.code) : tr("Could not reach the server. Please try again."));
    } finally {
      setBusy(false);
    }
  }

  async function revokeContact(contactId: string) {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const res = await apiClient.contacts.revoke(contactId);
      setContacts((prev) =>
        (prev ?? []).map((item) => (item.id === contactId ? res.contact : item)),
      );
      setNotice(tr("Trusted contact revoked."));
    } catch (err) {
      setError(err instanceof ApiError ? tr.label(err.code) : tr("Could not reach the server. Please try again."));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <Title
        title={tr("Trusted contacts")}
        description={tr(
          "Invite people you trust for SOS alerts, location sharing, and walking buddy checks.",
        )}
      />
      <Notice>
        {tr(
          "SMS invitations and alerts run in simulated delivery mode in this build unless an external gateway is configured.",
        )}
      </Notice>
      {error && <Alert>{error}</Alert>}
      {notice && (
        <p className="status-pill" role="status">
          {notice}
        </p>
      )}
      {needsConsent && (
        <Card>
          <h2>{tr("Consent required")}</h2>
          <p>
            {tr(
              "Allow storing and sharing alerts with your trusted contacts before sending an invitation.",
            )}
          </p>
          <Button variant="primary" loading={busy} onClick={() => void grantConsent()}>
            {tr("Allow trusted contact sharing")}
          </Button>
        </Card>
      )}
      <Card>
        <form
          className="feature-form"
          onSubmit={(e) => {
            e.preventDefault();
            void addContact(e.currentTarget);
          }}
        >
          <fieldset disabled={busy}>
            <Field name="displayName" label={tr("Contact name")} required maxLength={100} />
            <Field
              name="relationshipLabel"
              label={tr("Relationship (optional)")}
              maxLength={64}
            />
            <label className="field">
              {tr("Invitation channel")}
              <select
                className="input"
                value={channel}
                onChange={(e) => setChannel(e.target.value as "sms" | "in_app")}
              >
                <option value="sms">{tr("SMS demo confirmation")}</option>
                <option value="in_app">{tr("In-app Adey member")}</option>
              </select>
            </label>
            {channel === "sms" ? (
              <Field
                name="phone"
                label={tr("Phone with country code (for example +251911234567)")}
                type="tel"
                required
              />
            ) : (
              <Field
                name="targetProfileId"
                label={tr("Member profile ID")}
                required
                maxLength={64}
              />
            )}
            <Button type="submit" loading={busy}>
              {tr("Invite trusted contact")}
            </Button>
          </fieldset>
        </form>
      </Card>
      {loading ? (
        <Skeleton />
      ) : !contacts?.length ? (
        <Empty>{tr("No trusted contacts added yet.")}</Empty>
      ) : (
        contacts.map((c) => (
          <Card key={c.id}>
            <h2>{c.display_name}</h2>
            <p className="field-hint">
              {c.relationship_label ? `${c.relationship_label} · ` : ""}
              {tr.label(c.contact_channel)} · {tr.label(c.status)}
            </p>
            {c.simulated_confirmation_code && (
              <p className="field-hint">
                {tr("Demo confirmation code")}: <code>{c.simulated_confirmation_code}</code>
              </p>
            )}
            {c.status === "invited" && (
              <div className="action-row">
                <input
                  className="input"
                  aria-label={tr("Confirmation code")}
                  placeholder={tr("Confirmation code")}
                  value={confirmCodes[c.id] ?? ""}
                  onChange={(e) =>
                    setConfirmCodes((prev) => ({ ...prev, [c.id]: e.target.value }))
                  }
                />
                <Button
                  variant="primary"
                  disabled={busy}
                  onClick={() => void confirmContact(c)}
                >
                  {tr("Confirm contact")}
                </Button>
              </div>
            )}
            {c.status !== "revoked" && (
              <Button
                variant="quiet"
                disabled={busy}
                onClick={() => void revokeContact(c.id)}
              >
                {tr("Revoke contact")}
              </Button>
            )}
          </Card>
        ))
      )}
    </>
  );
}

function SosSettingsSection() {
  const tr = useUiTranslation();
  const { data, t } = useFeatures();
  const [pinInput, setPinInput] = useState("");
  const [pinCurrentPassword, setPinCurrentPassword] = useState("");
  const [pinCurrentPin, setPinCurrentPin] = useState("");
  const [pinBusy, setPinBusy] = useState(false);
  const [pinError, setPinError] = useState<string | null>(null);
  const [pinStatus, setPinStatus] = useState<string | null>(null);
  const [methods, setMethods] = useState<{
    sos: "button" | "voice" | "shake";
    duress: "button" | "voice" | "shake";
  }>(() => ({
    sos: data?.guards.sos.method ?? "button",
    duress: data?.guards.duress.method ?? "button",
  }));
  const [voiceMicError, setVoiceMicError] = useState<{
    sos: string | null;
    duress: string | null;
  }>({ sos: null, duress: null });

  async function handleMethodChange(
    mode: "sos" | "duress",
    next: "button" | "voice" | "shake",
  ) {
    if (next !== "voice") {
      setVoiceMicError((prev) => ({ ...prev, [mode]: null }));
      setMethods((prev) => ({ ...prev, [mode]: next }));
      return;
    }
    const res = await checkMicrophoneReady();
    if (res === "ready") {
      setVoiceMicError((prev) => ({ ...prev, [mode]: null }));
      setMethods((prev) => ({ ...prev, [mode]: "voice" }));
      return;
    }
    setVoiceMicError((prev) => ({
      ...prev,
      [mode]:
        res === "unsupported"
          ? tr("Voice activation is unavailable in this browser. Use the button trigger.")
          : tr(
              "Microphone access is required for voice mode. Please allow microphone permission in your browser to use this feature.",
            ),
    }));
  }

  if (!data) return null;

  async function saveDuressPin(e: React.FormEvent) {
    e.preventDefault();
    if (!pinCurrentPassword.trim()) {
      setPinError(tr("Enter your current password to confirm this change."));
      return;
    }
    setPinBusy(true);
    setPinError(null);
    setPinStatus(null);
    try {
      await apiClient.safety.setDuressPin({
        duressPin: pinInput.trim(),
        currentPassword: pinCurrentPassword,
        ...(pinCurrentPin.trim() ? { currentDuressPin: pinCurrentPin.trim() } : {}),
      });
      setPinInput("");
      setPinCurrentPassword("");
      setPinCurrentPin("");
      setPinStatus(tr("Duress PIN updated on your account."));
    } catch (err) {
      setPinError(
        err instanceof ApiError ? tr.label(err.code) : tr("Could not save duress PIN."),
      );
    } finally {
      setPinBusy(false);
    }
  }

  return (
    <>
      <Title
        title={t("sosSettings")}
        description={tr("Configure your duress PIN and foreground emergency triggers.")}
      />
      <Notice>
        {tr(
          "Voice and shake detection run only while this screen is open in the foreground, not as an always-listening system service.",
        )}
      </Notice>
      <Card>
        <h2>{tr("Duress PIN")}</h2>
        <p className="field-hint">
          {tr(
            "Entering your 4–12 digit duress PIN while cancelling an SOS can keep silent duress records protected.",
          )}
        </p>
        {pinError && <Alert>{pinError}</Alert>}
        {pinStatus && (
          <p className="status-pill" role="status">
            {pinStatus}
          </p>
        )}
        <form className="feature-form" onSubmit={(e) => void saveDuressPin(e)}>
          <label className="field">
            {tr("Current account password")}
            <input
              className="input"
              type="password"
              autoComplete="current-password"
              required
              value={pinCurrentPassword}
              onChange={(e) => setPinCurrentPassword(e.target.value)}
            />
          </label>
          <label className="field">
            {tr("Current duress PIN (required if already set)")}
            <input
              className="input"
              type="password"
              inputMode="numeric"
              minLength={4}
              maxLength={12}
              pattern="\d{4,12}"
              value={pinCurrentPin}
              onChange={(e) => setPinCurrentPin(e.target.value)}
            />
          </label>
          <label className="field">
            {tr("New 4–12 digit duress PIN")}
            <input
              className="input"
              type="password"
              inputMode="numeric"
              minLength={4}
              maxLength={12}
              pattern="\d{4,12}"
              required
              value={pinInput}
              onChange={(e) => setPinInput(e.target.value)}
            />
          </label>
          <Button type="submit" loading={pinBusy} disabled={!pinCurrentPassword.trim()}>
            {tr("Save duress PIN")}
          </Button>
        </form>
      </Card>
      <div className="feature-columns">
        {(["sos", "duress"] as const).map((mode) => {
          const activeMethod = methods[mode];
          return (
            <Card key={mode}>
              <h2>{mode.toUpperCase()}</h2>
              <FeatureForm
                label={tr("Save activation settings")}
                reset={false}
                submit={(f) => {
                  const chosenMethod = value(f, "method") as "button" | "voice" | "shake";
                  const fallbackPhrase =
                    data.guards[mode].phrase ||
                    (mode === "duress"
                      ? DEFAULT_DURESS_PHRASE
                      : DEFAULT_SOS_PHRASE);
                  return {
                    type: "guard",
                    mode,
                    method: chosenMethod,
                    phrase:
                      chosenMethod === "voice"
                        ? value(f, "phrase") || fallbackPhrase
                        : fallbackPhrase,
                    interval: Number(value(f, "interval")),
                    nearby: f.get("nearby") === "on",
                  };
                }}
              >
                <label className="field">
                  {tr("Activation method")}
                  <select
                    className="input"
                    name="method"
                    value={activeMethod}
                    onChange={(e) =>
                      void handleMethodChange(
                        mode,
                        e.target.value as "button" | "voice" | "shake",
                      )
                    }
                  >
                    {["button", "voice", "shake"].map((m) => (
                      <option key={m} value={m}>
                        {tr.label(m)}
                      </option>
                    ))}
                  </select>
                </label>
                {voiceMicError[mode] && (
                  <div className="stack-sm">
                    <Alert>{voiceMicError[mode]}</Alert>
                    <Button
                      type="button"
                      variant="secondary"
                      onClick={() => void handleMethodChange(mode, "voice")}
                    >
                      {tr("Enable microphone")}
                    </Button>
                  </div>
                )}
                {activeMethod === "voice" && (
                  <Field
                    name="phrase"
                    label={tr("Trigger phrase (3–60 characters)")}
                    value={data.guards[mode].phrase}
                    required
                    maxLength={60}
                  />
                )}
                <label className="field">
                  {tr("Repeat alert interval while active")}
                  <select
                    className="input"
                    name="interval"
                    defaultValue={data.guards[mode].interval}
                  >
                    {[15, 30, 60, 120].map((n) => (
                      <option key={n} value={n}>
                        {n} {tr("seconds")}
                      </option>
                    ))}
                  </select>
                  <span className="field-hint">
                    {tr(
                      "While an alert is active and this screen stays open, how often Adey silently re-sends a check-in ping to your trusted contacts.",
                    )}
                  </span>
                </label>
                <label className="check-label">
                  <input
                    type="checkbox"
                    name="nearby"
                    defaultChecked={data.guards[mode].nearby}
                  />
                  {tr("Include nearby-user safety alerts when eligible")}
                </label>
              </FeatureForm>
            </Card>
          );
        })}
      </div>
      <Go page="contacts">{tr("Emergency contacts")}</Go>
    </>
  );
}

function VerificationSection() {
  const tr = useUiTranslation();
  const { user, refresh } = useAuth();
  const userIsGuest = user?.isGuest ?? false;
  const userVerified = user?.isFaydaVerified ?? false;
  const isVerifier = Boolean(
    user?.roles?.some((r) => ["human_verifier", "admin"].includes(r)),
  );

  const [myApplications, setMyApplications] = useState<VerificationApplicationItem[]>([]);
  const [queue, setQueue] = useState<VerificationApplicationItem[]>([]);
  const [pendingListings, setPendingListings] = useState<ServiceListingItem[]>([]);
  const [pendingResources, setPendingResources] = useState<ResourceItem[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (userIsGuest) return;
    const controller = new AbortController();
    apiClient.verification
      .myApplications({ signal: controller.signal })
      .then((res) => {
        if (!controller.signal.aborted) setMyApplications(res.applications);
      })
      .catch(() => {
        if (!controller.signal.aborted) setMyApplications([]);
      });
    return () => controller.abort();
  }, [userIsGuest]);

  useEffect(() => {
    if (userIsGuest || !isVerifier) return;
    const controller = new AbortController();
    apiClient.verification
      .verifierQueue({ signal: controller.signal })
      .then((qRes) => {
        if (!controller.signal.aborted) setQueue(qRes.applications);
      })
      .catch(() => {
        if (!controller.signal.aborted) setQueue([]);
      });
    apiClient.institutions
      .verifierQueues({ signal: controller.signal })
      .then((res) => {
        if (!controller.signal.aborted) {
          setPendingListings(res.listings);
          setPendingResources(res.resources);
        }
      })
      .catch(() => {
        if (!controller.signal.aborted) {
          setPendingListings([]);
          setPendingResources([]);
        }
      });
    return () => controller.abort();
  }, [isVerifier, userIsGuest]);

  async function toggleFayda(nextState: boolean) {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const res = await apiClient.verification.toggleFaydaDemo(nextState);
      await refresh();
      setNotice(res.fayda.notice);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? tr.label(err.code)
          : tr("Could not update prototype verification."),
      );
    } finally {
      setBusy(false);
    }
  }

  async function reviewApp(
    appId: string,
    decision: "approved" | "rejected",
  ) {
    setBusy(true);
    setError(null);
    try {
      const res = await apiClient.verification.review(appId, {
        decision,
        contactChecked: true,
        evidenceChecked: true,
        decisionNotes:
          decision === "approved" ? "Verified by human reviewer." : "Insufficient documentation.",
      });
      setQueue((prev) =>
        prev.map((item) => (item.id === appId ? res.application : item)),
      );
      setNotice(
        decision === "approved"
          ? tr("Application approved.")
          : tr("Application rejected."),
      );
    } catch (err) {
      setError(
        err instanceof ApiError
          ? tr.label(err.code)
          : tr("Could not save review decision."),
      );
    } finally {
      setBusy(false);
    }
  }

  async function reviewListingItem(listingId: string, approved: boolean) {
    setBusy(true);
    setError(null);
    try {
      await apiClient.institutions.reviewListing({
        listingId,
        verificationStatus: approved ? "approved" : "rejected",
        acceptsReferrals: approved,
        availabilityVerified: approved,
      });
      setPendingListings((prev) => prev.filter((item) => item.id !== listingId));
      setNotice(approved ? tr("Service listing approved.") : tr("Service listing rejected."));
    } catch (err) {
      setError(
        err instanceof ApiError ? tr.apiError(err, err.code) : tr("Could not review listing."),
      );
    } finally {
      setBusy(false);
    }
  }

  async function reviewResourceItem(
    resourceId: string,
    decision: "approved" | "needs_correction",
  ) {
    setBusy(true);
    setError(null);
    try {
      await apiClient.institutions.reviewResource({ resourceId, decision });
      setPendingResources((prev) => prev.filter((item) => item.id !== resourceId));
      setNotice(
        decision === "approved"
          ? tr("Resource guide published.")
          : tr("Resource marked for correction."),
      );
    } catch (err) {
      setError(
        err instanceof ApiError ? tr.apiError(err, err.code) : tr("Could not review resource."),
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <Title title={tr("Identity & partner verification")} />
      <Notice>
        {tr(
          "Fayda verification runs in prototype simulation mode here; organization and professional credentials are reviewed by human verifiers with encrypted evidence storage.",
        )}
      </Notice>
      {error && <Alert>{error}</Alert>}
      {notice && (
        <p className="status-pill" role="status">
          {notice}
        </p>
      )}
      {userIsGuest ? (
        <Card>
          <p>{tr("Sign in with an Adey account to verify your ID or apply as a partner organization.")}</p>
        </Card>
      ) : (
        <>
          <Card>
            <h2>
              {userVerified
                ? tr("Walking Buddy ID verified")
                : tr("Verify your ID for Walking Buddy")}
            </h2>
            <p className="field-hint">
              {userVerified
                ? tr("Your ID badge is active for Walking Buddy matching.")
                : tr("To use Walking Buddy matching, you need to verify your ID with Fayda first.")}
            </p>
            <div className="action-row">
              <Button
                variant={userVerified ? "quiet" : "primary"}
                loading={busy}
                onClick={() => void toggleFayda(!userVerified)}
              >
                {userVerified
                  ? tr("Clear prototype badge")
                  : tr("Simulate successful verification")}
              </Button>
              <Go page="buddy">{tr("Walking Buddy")}</Go>
              <a
                className="feature-link"
                href="https://id.gov.et/authentication"
                target="_blank"
                rel="noopener noreferrer"
                referrerPolicy="no-referrer"
              >
                {tr("Fayda information ↗")}
              </a>
            </div>
          </Card>

          <OrganizationApplicationsCard
            applications={myApplications}
            onUploaded={(appId, updated) =>
              setMyApplications((prev) => prev.map((a) => (a.id === appId ? updated : a)))
            }
          />

          <OrganizationApplicationForm
            onSubmitted={(app) => setMyApplications((prev) => [app, ...prev])}
          />

          <Card>
            <h2>{tr("Professional accounts")}</h2>
            <p className="field-hint">
              {tr(
                "Professionals do not register independently. Your verified partner institution creates your account from the Partner portal, and you sign in on the Sign in page with those credentials.",
              )}
            </p>
            <div className="action-row">
              <Go page="professional" variant="secondary">
                {tr("Professional portal")}
              </Go>
              <Go page="partner" variant="quiet">
                {tr("Partner portal")}
              </Go>
            </div>
          </Card>

          {isVerifier && (
            <>
              <Card>
                <h2>{tr("Human verifier review queue")}</h2>
                {!queue.length ? (
                  <Empty>{tr("No verification applications in the queue.")}</Empty>
                ) : (
                  queue.map((item) => {
                    const orgName =
                      typeof item.submitted_payload?.name === "string"
                        ? item.submitted_payload.name
                        : null;
                    const orgType =
                      typeof item.submitted_payload?.org_type === "string"
                        ? item.submitted_payload.org_type
                        : null;
                    const region =
                      typeof item.submitted_payload?.region === "string"
                        ? item.submitted_payload.region
                        : null;
                    const specialty =
                      typeof item.submitted_payload?.specialty === "string"
                        ? item.submitted_payload.specialty
                        : null;
                    const contactNotes =
                      typeof item.submitted_payload?.verification_contact_notes === "string"
                        ? item.submitted_payload.verification_contact_notes
                        : null;
                    return (
                      <div key={item.id} className="reply-item">
                        <p>
                          <strong>{tr.label(item.target_type)}</strong> · {tr.label(item.status)}
                          {orgName ? ` · ${orgName}` : ""}
                          {orgType ? ` (${tr.label(orgType)})` : ""}
                          {specialty ? ` · ${tr.label(specialty)}` : ""}
                          {region ? ` · ${region}` : ""}
                        </p>
                        {contactNotes && (
                          <p className="field-hint">
                            {tr("Verification notes")}: {contactNotes}
                          </p>
                        )}
                        {item.evidence_refs.map((ev) => (
                          <a
                            key={ev.id}
                            className="feature-link"
                            href={`/api/verification/${encodeURIComponent(item.id)}/evidence?evidenceId=${encodeURIComponent(ev.id)}`}
                          >
                            {ev.original_filename}
                          </a>
                        ))}
                        {["pending", "in_review"].includes(item.status) && (
                          <div className="action-row">
                            <Button
                              variant="primary"
                              disabled={busy}
                              onClick={() => void reviewApp(item.id, "approved")}
                            >
                              {tr("Approve")}
                            </Button>
                            <Button
                              variant="quiet"
                              disabled={busy}
                              onClick={() => void reviewApp(item.id, "rejected")}
                            >
                              {tr("Reject")}
                            </Button>
                          </div>
                        )}
                      </div>
                    );
                  })
                )}
              </Card>

              {pendingListings.length > 0 && (
                <Card>
                  <h2>{tr("Pending service listings review")}</h2>
                  {pendingListings.map((listing) => (
                    <div key={listing.id} className="reply-item">
                      <span className="eyebrow">
                        {tr.label(listing.category)} · {listing.region}
                      </span>
                      <h3>{listing.name.text}</h3>
                      <p className="field-hint">
                        {tr("Source")}: {listing.source_provenance}
                      </p>
                      <div className="action-row">
                        <Button
                          variant="primary"
                          disabled={busy}
                          onClick={() => void reviewListingItem(listing.id, true)}
                        >
                          {tr("Approve listing")}
                        </Button>
                        <Button
                          variant="quiet"
                          disabled={busy}
                          onClick={() => void reviewListingItem(listing.id, false)}
                        >
                          {tr("Reject listing")}
                        </Button>
                      </div>
                    </div>
                  ))}
                </Card>
              )}

              {pendingResources.length > 0 && (
                <Card>
                  <h2>{tr("Pending resources review")}</h2>
                  {pendingResources.map((resItem) => (
                    <div key={resItem.id} className="reply-item">
                      <span className="eyebrow">
                        {tr.label(resItem.category)} · {tr.label(resItem.status)}
                      </span>
                      <h3>{resItem.title.text}</h3>
                      <p>{resItem.summary.text}</p>
                      <div className="action-row">
                        <Button
                          variant="primary"
                          disabled={busy}
                          onClick={() => void reviewResourceItem(resItem.id, "approved")}
                        >
                          {tr("Approve & publish")}
                        </Button>
                        <Button
                          variant="quiet"
                          disabled={busy}
                          onClick={() => void reviewResourceItem(resItem.id, "needs_correction")}
                        >
                          {tr("Request correction")}
                        </Button>
                      </div>
                    </div>
                  ))}
                </Card>
              )}
            </>
          )}
        </>
      )}
    </>
  );
}

export function MySpaceFeature({ page }: { page: string }) {
  const tr = useUiTranslation();
  const { data, t, act } = useFeatures(),
    { user, logout, quickLock, refresh } = useAuth();
  const task = useTask();
  const [confirm, setConfirm] = useState(false);
  const [deleteAccountConfirm, setDeleteAccountConfirm] = useState(false);
  const [deletePassword, setDeletePassword] = useState("");
  const [exportPassword, setExportPassword] = useState("");
  const [govNotice, setGovNotice] = useState<string | null>(null);
  const [govError, setGovError] = useState<string | null>(null);
  const [govBusy, setGovBusy] = useState(false);

  if (!data) return null;
  if (page === "permissions") return <PermissionsSection />;
  if (page === "languages") return <LanguagesSection />;
  if (page === "notifications") return <CircleNotificationsSection />;
  if (page === "contacts") return <TrustedContactsSection />;
  if (page === "sos-settings") return <SosSettingsSection />;
  if (page === "verification") return <VerificationSection />;

  async function savePseudonym(form: HTMLFormElement) {
    const fd = new FormData(form);
    const pseudonymHandle = value(fd, "pseudonymHandle");
    setGovBusy(true);
    setGovError(null);
    setGovNotice(null);
    try {
      await apiClient.account.updatePublicProfile({ pseudonymHandle });
      await refresh();
      setGovNotice(tr("Community pseudonym updated."));
    } catch (err) {
      setGovError(
        err instanceof ApiError ? tr.label(err.code) : tr("Could not update profile."),
      );
    } finally {
      setGovBusy(false);
    }
  }

  async function exportAccountArchive(e: React.FormEvent) {
    e.preventDefault();
    if (!exportPassword.trim()) {
      setGovError(tr("Enter your current password to confirm this change."));
      return;
    }
    setGovBusy(true);
    setGovError(null);
    setGovNotice(null);
    try {
      const stepUp = await apiClient.auth.requestStepUp(exportPassword);
      const res = await apiClient.account.exportData({ stepUpToken: stepUp.stepUpToken });
      download(
        "adey-account-export.json",
        JSON.stringify(res.exportData, null, 2),
        "application/json",
      );
      setExportPassword("");
      setGovNotice(tr("Account data JSON archive downloaded."));
    } catch (err) {
      setGovError(err instanceof ApiError ? tr.label(err.code) : tr("Export failed."));
    } finally {
      setGovBusy(false);
    }
  }

  async function permanentlyDeleteAccount() {
    if (!deletePassword.trim()) {
      setGovError(tr("Enter your current password to delete your account."));
      return;
    }
    setGovBusy(true);
    setGovError(null);
    try {
      await apiClient.account.deleteAccount(deletePassword);
      setDeletePassword("");
      location.replace("/signin");
    } catch (err) {
      setGovError(
        err instanceof ApiError ? tr.label(err.code) : tr("Could not delete account."),
      );
      setGovBusy(false);
    }
  }
  return (
    <>
      <Title
        title={t("space")}
        description={tr("Your profile, preferences, and personal tools.")}
      />
      <Card className="profile-card">
        <span className="profile-avatar">{user?.displayName?.[0] ?? "✳"}</span>
        <div>
          <h2>
            {user?.email?.endsWith("@preview.invalid")
              ? tr("UI preview")
              : (user?.displayName ?? tr("Your account"))}
          </h2>
          {!user?.email?.endsWith("@preview.invalid") && (
            <p>{user?.email ?? user?.phoneNumber}</p>
          )}
          <p className="field-hint">
            {tr(
              user?.email?.endsWith("@preview.invalid")
                ? "Preview session · No sign-in needed. Fictional data only."
                : "Signed in · Your email or phone number is never shown in circles.",
            )}
          </p>
        </div>
      </Card>
      <div className="settings-groups">
        <section>
          <h2>{tr("Preferences & safety")}</h2>
          {[
            ["languages", t("languages")],
            ["sos-settings", t("sosSettings")],
            ["permissions", t("permissions")],
            ["notifications", t("notifications")],
            ["contacts", t("contacts")],
            ["voice", t("voice")],
          ].map(([page, label]) => (
            <Go key={page} page={page}>
              {label}
            </Go>
          ))}
        </section>
        <section>
          <h2>{tr("Your library & access")}</h2>
          <Go page="saved">{tr("Saved reading & posts")}</Go>
          <Go page="messages">{tr("Private conversations")}</Go>
          <Go page="sms">{tr("SMS / feature-phone demo")}</Go>
          <Go page="verification">{tr("Verification")}</Go>
          <a className="button button-secondary" href="/calendar">
            {tr("Open period tracker")}
          </a>
        </section>
        <section>
          <h2>{tr("Institutional & partner tools")}</h2>
          <Go page="partner">{tr("Institutional workspace")}</Go>
          <Go page="professional">{tr("Professional portal")}</Go>
          <Go page="studio">{tr("Professional publishing")}</Go>
          <Go page="moderation">{tr("Moderation & feedback")}</Go>
          <Go page="insights">{tr("Policymaker dashboard")}</Go>
        </section>
      </div>
      {user?.isGuest ? (
        <Card>
          <h2>{tr("Demo data controls")}</h2>
          <p>
            {tr(
              "Workspace expires {expires}. Reset clears personal tools and practice entries. Shared circle posts and private conversations are separate; delete your posts in their circles. Stop location sharing in Trusted people.",
            ).replace("{expires}", new Date(data.expiresAt).toLocaleString(tr.locale))}
          </p>
          <label className="check-label">
            <input
              type="checkbox"
              checked={confirm}
              onChange={(e) => setConfirm(e.target.checked)}
            />
            {tr("Reset all demo workspace data and withdraw storage consent.")}
          </label>
          <Button
            disabled={!confirm}
            variant="secondary"
            onClick={() =>
              void act({ type: "clearData" }).then((ok) => {
                if (ok) setConfirm(false);
              })
            }
          >
            {tr("Reset demo workspace")}
          </Button>
        </Card>
      ) : (
        <Card>
          <h2>{tr("Privacy, pseudonym & account governance")}</h2>
          {govError && <Alert>{govError}</Alert>}
          {govNotice && (
            <p className="status-pill" role="status">
              {govNotice}
            </p>
          )}
          <form
            className="feature-form"
            onSubmit={(e) => {
              e.preventDefault();
              void savePseudonym(e.currentTarget);
            }}
          >
            <Field
              name="pseudonymHandle"
              label={tr("Community pseudonym")}
              value={user?.pseudonymHandle ?? ""}
              required
              maxLength={32}
            />
            <Button type="submit" variant="secondary" loading={govBusy}>
              {tr("Update pseudonym")}
            </Button>
          </form>
          <form
            className="feature-form"
            onSubmit={(e) => {
              void exportAccountArchive(e);
            }}
          >
            <label className="field">
              {tr("Current password to export account archive")}
              <input
                className="input"
                type="password"
                autoComplete="current-password"
                required
                value={exportPassword}
                onChange={(e) => setExportPassword(e.target.value)}
              />
            </label>
            <Button type="submit" variant="secondary" loading={govBusy} disabled={!exportPassword.trim()}>
              {tr("Download account JSON archive")}
            </Button>
          </form>
          <label className="field">
            {tr("Current password to delete account")}
            <input
              className="input"
              type="password"
              autoComplete="current-password"
              value={deletePassword}
              onChange={(e) => setDeletePassword(e.target.value)}
            />
          </label>
          <label className="check-label">
            <input
              type="checkbox"
              checked={deleteAccountConfirm}
              onChange={(e) => setDeleteAccountConfirm(e.target.checked)}
            />
            {tr("Permanently delete my account and erase my personal records.")}
          </label>
          <Button
            variant="quiet"
            disabled={!deleteAccountConfirm || !deletePassword.trim() || govBusy}
            onClick={() => void permanentlyDeleteAccount()}
          >
            {tr("Delete my account permanently")}
          </Button>
        </Card>
      )}
      {task.error && <Alert>{tr(task.error)}</Alert>}
      <div className="action-row">
        <Button loading={task.busy} onClick={() => void task.run(logout)}>
          {tr("Sign out")}
        </Button>
        {!user?.isGuest && (
          <Button
            variant="secondary"
            loading={task.busy}
            onClick={() => void task.run(quickLock)}
          >
            {tr("Quick lock all sessions")}
          </Button>
        )}
      </div>
      <Notice>
        {tr(
          "Quick exit hides the interface; it cannot erase browser history, downloaded files, or activity visible to someone with access to this device.",
        )}
      </Notice>
    </>
  );
}
