"use client";
import { useEffect, useRef, useState } from "react";
import { useUiTranslation } from "@/context/LocaleContext";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Alert } from "@/components/ui/alert";
import { Skeleton } from "@/components/ui/skeleton";
import { apiClient } from "@/lib/api-client";
import type {
  SupportRequest,
  SupportConfig,
  SupportNeed,
  SupportScenario,
} from "@/types/api";
import { useFeatures } from "./feature-provider";
import {
  Act,
  Empty,
  FeatureForm,
  Field,
  Go,
  Notice,
  Tabs,
  Title,
  useTask,
  useNow,
  value,
} from "./shared";
const centers = [
  {
    id: "one-stop",
    name: "Sample one-stop center",
    kind: "one-stop",
    lat: 9.004,
    lng: 38.781,
    x: 64,
    y: 59,
    services: "Integrated health, legal and psychosocial referrals.",
  },
  {
    id: "legal",
    name: "Sample legal support center",
    kind: "legal",
    lat: 9.025,
    lng: 38.757,
    x: 35,
    y: 25,
    services: "Legal information and referral requests.",
  },
  {
    id: "hospital",
    name: "Sample hospital",
    kind: "hospital",
    lat: 9.013,
    lng: 38.769,
    x: 49,
    y: 42,
    services: "Health consultations and medical referrals.",
  },
  {
    id: "police",
    name: "Sample police station",
    kind: "police",
    lat: 8.995,
    lng: 38.76,
    x: 27,
    y: 72,
    services: "Protection and reporting information.",
  },
];
function distance(
  a: { lat: number; lng: number },
  b: { lat: number; lng: number },
) {
  const r = (n: number) => (n * Math.PI) / 180,
    dlat = r(a.lat - b.lat),
    dlng = r(a.lng - b.lng),
    h =
      Math.sin(dlat / 2) ** 2 +
      Math.cos(r(a.lat)) * Math.cos(r(b.lat)) * Math.sin(dlng / 2) ** 2;
  return 6371 * 2 * Math.atan2(Math.sqrt(h), Math.sqrt(1 - h));
}
export function SupportFeature({ page }: { page: string }) {
  const tr = useUiTranslation();
  const { data, t } = useFeatures();
  if (!data) return null;
  return (
    <>
      <Title
        title={t("support")}
        description={tr("Choose the kind of support you want.")}
      />
      <Tabs
        active={page === "family" ? "support" : page}
        items={[
          ["support", t("buddy")],
          ["report", t("report")],
          ["consultation", t("consultation")],
        ]}
      />
      {page === "report" ? (
        <ReportFeature />
      ) : page === "consultation" ? (
        <>
          <Notice>
            {tr(
              "Professional identities and conversations are simulated. Only you can start a conversation.",
            )}
          </Notice>
          <div className="reading-grid">
            {(["legal", "health", "emotional"] as const).map((type) => (
              <Card key={type}>
                <span className="eyebrow">{tr("Demo professional")}</span>
                <h2>
                  {type === "emotional"
                    ? tr("Psychosocial support")
                    : type === "health"
                      ? tr("Health consultation")
                      : tr("Legal consultation")}
                </h2>
                <p>
                  {tr(
                    "Explore this conversation privately. No real appointment or message is sent.",
                  )}
                </p>
                <Act
                  command={{
                    type: "thread",
                    person: `Demo ${type} professional`,
                    professional: true,
                  }}
                  variant="primary"
                >
                  {tr("Start conversation")}
                </Act>
                <Go page="messages">{tr("Open private conversations")}</Go>
                <Go page="report">{tr("Request a referral instead")}</Go>
              </Card>
            ))}
          </div>
        </>
      ) : (
        <>
          <div className="section-row">
            <h2>
              {page === "family"
                ? tr("Family & trusted people")
                : tr("Walking together")}
            </h2>
            <Go page={page === "family" ? "support" : "family"}>
              {page === "family"
                ? tr("Walking buddy")
                : tr("Family live-location demo")}
            </Go>
          </div>
          <Notice>
            {tr(
              "All centers, people, and shared positions on this map are illustrative. They are not verified destinations or live locations of real people.",
            )}
          </Notice>
          <div className="support-feature-grid">
            <Directory />
            <div>
              {page === "family" ? <FamilyFeature /> : <BuddyFeature />}
            </div>
          </div>
        </>
      )}
    </>
  );
}
function Directory() {
  const tr = useUiTranslation();
  const now = useNow();
  const { data } = useFeatures();
  const [kind, setKind] = useState("all"),
    [selected, setSelected] = useState("one-stop"),
    [position, setPosition] = useState<{ lat: number; lng: number } | null>(
      null,
    ),
    [gps, setGps] = useState(""),
    [tick, setTick] = useState(0);
  const locationTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const watch = useRef<number | null>(null),
    generation = useRef(0);
  function stop() {
    generation.current++;
    if (locationTimer.current) clearTimeout(locationTimer.current);
    if (watch.current !== null)
      navigator.geolocation?.clearWatch(watch.current);
    watch.current = null;
    setPosition(null);
    setGps("");
  }
  useEffect(() => {
    const hidden = () => {
      if (document.hidden) stop();
    };
    window.addEventListener("adey:stop-device", stop);
    document.addEventListener("visibilitychange", hidden);
    return () => {
      window.removeEventListener("adey:stop-device", stop);
      document.removeEventListener("visibilitychange", hidden);
      stop();
    };
  }, []);
  useEffect(() => {
    if (!data?.permissions.location) queueMicrotask(stop);
  }, [data?.permissions.location]);
  useEffect(() => {
    const timer = setInterval(() => setTick((n) => n + 1), 5000);
    return () => clearInterval(timer);
  }, []);
  if (!data) return null;
  const origin = position ?? { lat: 8.992, lng: 38.789 },
    list = centers
      .filter((c) => kind === "all" || c.kind === kind)
      .sort((a, b) => distance(origin, a) - distance(origin, b)),
    place = centers.find((c) => c.id === selected);
  function locate() {
    if (!navigator.geolocation) {
      setGps(tr("Location is unavailable in this browser."));
      return;
    }
    stop();
    const epoch = generation.current;
    setGps(tr("Waiting for device permission…"));
    locationTimer.current = setTimeout(stop, 900000);
    watch.current = navigator.geolocation.watchPosition(
      (p) => {
        if (epoch !== generation.current || document.hidden) return;
        setPosition({ lat: p.coords.latitude, lng: p.coords.longitude });
        setGps(
          tr(
            "Device position updated. Accuracy ±{meters} m. Not uploaded.",
          ).replace("{meters}", String(Math.round(p.coords.accuracy))),
        );
      },
      () => {
        if (epoch === generation.current) {
          stop();
          setGps(
            tr(
              "Location was unavailable or denied. You can still explore the sample map.",
            ),
          );
        }
      },
      { timeout: 10000, maximumAge: 10000 },
    );
  }
  return (
    <div className="support-map-stack">
      <Card>
        <div className="filter-row">
          <label className="field">
            {tr("Service type")}
            <select
              className="input"
              value={kind}
              onChange={(e) => setKind(e.target.value)}
            >
              {["all", "one-stop", "legal", "hospital", "police"].map((k) => (
                <option key={k} value={k}>
                  {tr.label(k)}
                </option>
              ))}
            </select>
          </label>
        </div>
        <div
          className="service-map"
          aria-label={tr("Illustrative service map")}
        >
          <svg viewBox="0 0 400 300" aria-hidden="true">
            <rect width="400" height="300" fill="#e9eedf" />
            <path
              d="M0 80H400M0 200H400M90 0V300M290 0V300M0 300L400 0"
              stroke="#fffdf6"
              strokeWidth="25"
            />
            <path
              d="M0 80H400M0 200H400M90 0V300M290 0V300"
              stroke="#d8d6c8"
              strokeWidth="2"
            />
          </svg>
          {list.map((c) => (
            <button
              className={`service-pin pin-${tr.label(c.kind || "")}`}
              style={{ left: `${c.x}%`, top: `${c.y}%` }}
              key={c.id}
              aria-label={tr(c.name)}
              aria-pressed={selected === c.id}
              onClick={() => setSelected(c.id)}
            >
              {c.kind === "hospital"
                ? "+"
                : c.kind === "legal"
                  ? "§"
                  : c.kind === "police"
                    ? "P"
                    : "✳"}
            </button>
          ))}
          {data.buddy.phase === "active" && data.buddy.until > now && (
            <span
              className="person-pin"
              style={{ left: `${55 + Math.sin(tick) * 2}%`, top: "65%" }}
              title={tr("Simulated buddy position")}
            >
              L
            </span>
          )}
          {data.family
            .filter((m) => m.status === "sharing" && m.until > now)
            .map((m, i) => (
              <span
                className="person-pin family-pin"
                style={{ left: `${18 + i * 9}%`, top: "35%" }}
                key={m.id}
                title={`${tr("Simulated location")}: ${m.name}`}
              >
                {m.name[0]}
              </span>
            ))}
        </div>
        <div className="map-legend">
          {centers.map((c) => (
            <span key={c.id}>
              <i className={`pin-${tr.label(c.kind || "")}`} />
              {tr.label(c.kind || "")}
            </span>
          ))}
        </div>
        <p className="field-hint">
          {tr("Schematic map near Addis Ababa. Distances below use")}{" "}
          {position
            ? tr("your device position")
            : tr("sample Bole coordinates")}
          {tr("; pins represent sample services.")}
        </p>
        <div className="action-row">
          {!data.permissions.location ? (
            <Go page="permissions">{tr("Allow device location")}</Go>
          ) : (
            <Button variant="secondary" onClick={locate}>
              {tr("Show nearest sample to my device")}
            </Button>
          )}
          {position && (
            <Button variant="quiet" onClick={stop}>
              {tr("Stop device location")}
            </Button>
          )}
        </div>
        {gps && <p role="status">{gps}</p>}
      </Card>
      <div className="facility-list">
        {list.map((c, i) => (
          <button
            key={c.id}
            className={`facility-item ${selected === c.id ? "selected" : ""}`}
            onClick={() => setSelected(c.id)}
          >
            <span>
              <strong>{tr(c.name)}</strong>
              <small>
                {distance(origin, c).toFixed(1)} {tr("km")}{" "}
                {i === 0 ? tr("· nearest sample") : ""}
              </small>
            </span>
            <span aria-hidden="true">↗</span>
          </button>
        ))}
      </div>
      {place && (
        <Card>
          <span className="eyebrow">{tr("Sample details")}</span>
          <h2>{tr(place.name)}</h2>
          <p>{tr(place.services)}</p>
          <p>
            {tr(
              "Hours, accessibility, phone, and service availability are not verified. Do not use this sample as a real destination.",
            )}
          </p>
          <Go page="report">{tr("Explore referral request")}</Go>
          <FeatureForm
            label={tr("Save private demo feedback")}
            submit={(f) => ({
              type: "feedback",
              kind: "institution",
              subject: place.name,
              body: value(f, "body"),
            })}
          >
            <Field
              name="body"
              label={tr("Service quality or accessibility feedback")}
              type="textarea"
              required
            />
          </FeatureForm>
        </Card>
      )}
    </div>
  );
}
function BuddyFeature() {
  const tr = useUiTranslation();
  const now = useNow();
  const { data } = useFeatures();
  if (!data) return null;
  const b = data.buddy;
  return (
    <>
      <Card>
        <span className="eyebrow">{tr("Fictional match")}</span>
        <h2>{tr("Find a walking buddy")}</h2>
        {!data.verified ? (
          <>
            <p>
              {tr(
                "Real buddy matching needs an identity-verification integration. This step only simulates a verified profile.",
              )}
            </p>
            <Go page="verification">{tr("Complete demo verification")}</Go>
          </>
        ) : b.phase === "idle" ||
          b.phase === "ended" ||
          b.phase === "blocked" ? (
          <FeatureForm
            label={tr("Find a sample match")}
            submit={(f) => ({
              type: "buddyPlan",
              from: value(f, "from"),
              to: value(f, "to"),
              time: value(f, "time"),
            })}
          >
            <Field
              name="from"
              label={tr("Starting area")}
              required
              value="Bole"
              maxLength={120}
            />
            <Field
              name="to"
              label={tr("Destination")}
              required
              value="Mexico"
              maxLength={120}
            />
            <Field
              name="time"
              label={tr("Departure time")}
              type="time"
              required
              value="19:00"
            />
          </FeatureForm>
        ) : (
          <>
            <h3>{tr("Liya · demo buddy")}</h3>
            <p>
              {b.from} → {b.to} · {b.time}
            </p>
            <p className="status-pill">
              {tr.label(
                b.phase === "active" && b.until < now ? "expired" : b.phase,
              )}
            </p>
            <p>
              {tr(
                "Sample meeting point: a staffed, public place. No real meeting is arranged.",
              )}
            </p>
            {b.phase === "matched" && (
              <Act
                command={{ type: "buddy", action: "request" }}
                variant="primary"
              >
                {tr("Request buddy")}
              </Act>
            )}
            {b.phase === "requested" && (
              <Act command={{ type: "buddy", action: "accept-demo" }}>
                {tr("Simulate buddy accepting")}
              </Act>
            )}
            {b.phase === "accepted" && (
              <>
                <Notice>
                  {tr(
                    "Starting the walk shows a simulated partner position for 15 minutes. Your device position is never shared.",
                  )}
                </Notice>
                {data.permissions.sharing ? (
                  <Act
                    command={{ type: "buddy", action: "start" }}
                    variant="primary"
                  >
                    {tr("Start demo walk")}
                  </Act>
                ) : (
                  <Go page="permissions">{tr("Choose sharing consent")}</Go>
                )}
              </>
            )}
            {b.phase === "active" && (
              <Act command={{ type: "buddy", action: "end" }}>
                {tr("Arrived · end walk")}
              </Act>
            )}
            <div className="action-row">
              <Act command={{ type: "buddy", action: "reset" }}>
                {tr("Cancel")}
              </Act>
              <Act command={{ type: "buddy", action: "block" }}>
                {tr("Block demo buddy")}
              </Act>
            </div>
          </>
        )}
      </Card>
      <Card>
        <h2>{tr("Received requests")}</h2>
        {b.incoming ? (
          <>
            <p>{tr("Demo request from Liya · Bole → Mexico")}</p>
            <div className="action-row">
              <Act
                command={{ type: "buddy", action: "accept-incoming" }}
                disabled={!data.verified}
              >
                {tr("Accept request")}
              </Act>
              <Act command={{ type: "buddy", action: "decline-incoming" }}>
                {tr("Decline")}
              </Act>
            </div>
          </>
        ) : (
          <Empty>{tr("No pending requests.")}</Empty>
        )}
        <h3>{tr("Sent requests")}</h3>
        <p>
          {["requested", "accepted", "active"].includes(b.phase)
            ? `Liya · ${tr.label(b.phase)}`
            : tr("No pending sent requests.")}
        </p>
      </Card>
    </>
  );
}
function FamilyFeature() {
  const tr = useUiTranslation();
  const now = useNow();
  const { data } = useFeatures();
  if (!data) return null;
  return (
    <>
      <Card>
        <h2>{tr("Invite a trusted person")}</h2>
        <FeatureForm
          label={tr("Create demo invitation")}
          submit={(f) => ({ type: "familyInvite", name: value(f, "name") })}
        >
          <Field
            name="name"
            label={tr("Fictional name")}
            required
            maxLength={120}
          />
        </FeatureForm>
      </Card>
      {data.family.map((m) => (
        <Card key={m.id}>
          <h2>{m.name}</h2>
          <p className="status-pill">
            {tr.label(
              m.status === "sharing" && m.until < now ? "expired" : m.status,
            )}
          </p>
          {m.status === "invited" && (
            <Act command={{ type: "family", id: m.id, action: "accept-demo" }}>
              {tr("Simulate invitation accepted")}
            </Act>
          )}
          {["accepted", "stopped"].includes(m.status) && (
            <Act command={{ type: "family", id: m.id, action: "request" }}>
              {tr("Request location sharing")}
            </Act>
          )}
          {m.status === "requested" && (
            <>
              <p>
                {tr("The recipient has to consent. No real request was sent.")}
              </p>
              {data.permissions.sharing ? (
                <Act
                  command={{ type: "family", id: m.id, action: "consent-demo" }}
                >
                  {tr("Simulate consent for 15 minutes")}
                </Act>
              ) : (
                <Go page="permissions">
                  {tr("Allow simulated sharing first")}
                </Go>
              )}
            </>
          )}
          {["sharing", "requested"].includes(m.status) && (
            <Act command={{ type: "family", id: m.id, action: "stop" }}>
              {tr("Stop / cancel sharing")}
            </Act>
          )}
          <Act command={{ type: "family", id: m.id, action: "remove" }}>
            {tr("Remove person")}
          </Act>
        </Card>
      ))}
      {!data.family.length && (
        <Empty>{tr("No trusted people added yet.")}</Empty>
      )}
    </>
  );
}
export function ReportFeature() {
  const tr = useUiTranslation();
  const { recoveryCode, setRecoveryCode } = useFeatures();
  const [config, setConfig] = useState<SupportConfig | null>(null),
    [request, setRequest] = useState<SupportRequest | null>(null),
    [consent, setConsent] = useState(false),
    [referralConsent, setReferralConsent] = useState(false),
    [deleteConsent, setDeleteConsent] = useState(false);
  const task = useTask();
  const run = task.run;
  useEffect(() => {
    let stopped = false;
    queueMicrotask(() => {
      if (!stopped)
        void run(() => apiClient.support.getConfig()).then((c) => {
          if (c && !stopped) setConfig(c);
        });
    });
    return () => {
      stopped = true;
    };
  }, [run]);
  async function load() {
    const result = await task.run(() => apiClient.support.get(recoveryCode));
    if (result) setRequest(result);
  }
  return (
    <>
      <Notice>
        {tr(
          "Connected support demo: fictional scenarios only. Requests stay in the demo service for 24 hours. No institution, police station, or emergency hotline is contacted.",
        )}
      </Notice>
      {task.error && <Alert>{tr(task.error)}</Alert>}
      {!config ? (
        <>
          {task.busy ? (
            <Skeleton label={tr("Connecting to the support service…")} />
          ) : (
            <Button
              onClick={() =>
                void task
                  .run(() => apiClient.support.getConfig())
                  .then((c) => {
                    if (c) setConfig(c);
                  })
              }
            >
              {tr("Connect to support service")}
            </Button>
          )}
        </>
      ) : (
        <>
          <Card>
            <h2>{tr("Recovery code")}</h2>
            <p>
              {tr(
                "Keep this code to retrieve or delete your request. It stays in memory here, not browser storage.",
              )}
            </p>
            <label className="field">
              {tr("Request recovery code")}
              <input
                className="input recovery-input"
                disabled={task.busy}
                autoComplete="off"
                spellCheck={false}
                value={recoveryCode}
                onChange={(e) => {
                  setRecoveryCode(e.target.value.trim());
                  setRequest(null);
                }}
              />
            </label>
            <div className="action-row">
              <Button
                disabled={task.busy}
                variant="secondary"
                onClick={() => {
                  const bytes = crypto.getRandomValues(new Uint8Array(32));
                  setRecoveryCode(
                    Array.from(bytes, (b) =>
                      b.toString(16).padStart(2, "0"),
                    ).join(""),
                  );
                  setRequest(null);
                }}
              >
                {tr("Generate new code")}
              </Button>
              <Button
                disabled={task.busy || !recoveryCode}
                onClick={() => void load()}
              >
                {tr("Retrieve request")}
              </Button>
            </div>
          </Card>
          {!request ? (
            <Card>
              <h2>{tr("Request support from an institution")}</h2>
              <form
                className="feature-form"
                onSubmit={(e) => {
                  e.preventDefault();
                  const f = new FormData(e.currentTarget);
                  void task
                    .run(() =>
                      apiClient.support.create(
                        {
                          need: value(f, "need") as SupportNeed,
                          scenario: value(f, "scenario") as SupportScenario,
                          consent: true,
                          synthetic: true,
                        },
                        recoveryCode,
                      ),
                    )
                    .then((r) => {
                      if (r) setRequest(r);
                    });
                }}
              >
                <fieldset disabled={task.busy}>
                  <label className="field">
                    {tr("Support needed")}
                    <select name="need" className="input">
                      {["legal", "health", "emotional", "protection"].map(
                        (n) => (
                          <option key={n} value={n}>
                            {tr.label(n)}
                          </option>
                        ),
                      )}
                    </select>
                  </label>
                  <label className="field">
                    {tr("Situation")}
                    <select name="scenario" className="input">
                      {["relationship", "online", "workplace"].map((n) => (
                        <option key={n} value={n}>
                          {tr.label(n)}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label className="check-label">
                    <input
                      type="checkbox"
                      checked={consent}
                      onChange={(e) => setConsent(e.target.checked)}
                      required
                    />
                    {tr(
                      "I consent to storing this fictional request in the demo service for 24 hours.",
                    )}
                  </label>
                  <Button
                    type="submit"
                    loading={task.busy}
                    disabled={!consent || !/^[a-f0-9]{64}$/.test(recoveryCode)}
                  >
                    {tr("Send demo request")}
                  </Button>
                </fieldset>
              </form>
            </Card>
          ) : (
            <Card>
              <h2>{tr("Request status")}</h2>
              <p className="status-pill">{tr.label(request.status)}</p>
              <p>
                {tr.label(request.need || "")} {tr("· expires")}{" "}
                {new Date(request.expiresAt).toLocaleString(tr.locale)}
              </p>
              <ol className="timeline">
                {request.events.map((event, i) => (
                  <li key={i}>
                    <strong>{tr.label(event.type)}</strong>
                    <small>
                      {new Date(event.at).toLocaleString(tr.locale)}
                    </small>
                  </li>
                ))}
              </ol>
              <Button
                disabled={task.busy}
                variant="secondary"
                onClick={() => void load()}
              >
                {tr("Refresh status")}
              </Button>
              {request.status === "referral_offered" && (
                <>
                  <h3>
                    {tr("Referral offered:")} {tr.label(request.referral || "")}
                  </h3>
                  <label className="check-label">
                    <input
                      type="checkbox"
                      checked={referralConsent}
                      onChange={(e) => setReferralConsent(e.target.checked)}
                    />
                    {tr("I consent to accepting this demo referral.")}
                  </label>
                  <div className="action-row">
                    <Button
                      disabled={!referralConsent || task.busy}
                      onClick={() =>
                        void task
                          .run(() =>
                            apiClient.support.decide(
                              {
                                action: "accept",
                                version: request.version,
                                consent: true,
                              },
                              recoveryCode,
                            ),
                          )
                          .then((r) => {
                            if (r) setRequest(r);
                          })
                      }
                    >
                      {tr("Accept referral")}
                    </Button>
                    <Button
                      variant="secondary"
                      disabled={task.busy}
                      onClick={() =>
                        void task
                          .run(() =>
                            apiClient.support.decide(
                              { action: "decline", version: request.version },
                              recoveryCode,
                            ),
                          )
                          .then((r) => {
                            if (r) setRequest(r);
                          })
                      }
                    >
                      {tr("Decline referral")}
                    </Button>
                  </div>
                </>
              )}
              <label className="check-label">
                <input
                  type="checkbox"
                  checked={deleteConsent}
                  onChange={(e) => setDeleteConsent(e.target.checked)}
                />
                {tr("Delete this request and its history permanently.")}
              </label>
              <Button
                variant="secondary"
                disabled={!deleteConsent || task.busy}
                onClick={() =>
                  void task
                    .run(() => apiClient.support.delete(recoveryCode))
                    .then((r) => {
                      if (r) {
                        setRequest(null);
                        setRecoveryCode("");
                        setDeleteConsent(false);
                      }
                    })
                }
              >
                {tr("Delete request")}
              </Button>
            </Card>
          )}
        </>
      )}
    </>
  );
}
export { PartnerFeature } from "./institution-workspace";
