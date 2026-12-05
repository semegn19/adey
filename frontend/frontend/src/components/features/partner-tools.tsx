"use client";
import { useCallback, useEffect, useState } from "react";
import { useUiTranslation } from "@/context/LocaleContext";
import { useAuth } from "@/context/AuthContext";
import { ApiError, apiClient } from "@/lib/api-client";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Alert } from "@/components/ui/alert";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Empty,
  Field,
  Go,
  Notice,
  Title,
  download,
  value,
} from "./shared";
import type {
  AnalyticsPeriodOption,
  ModerationCaseItem,
  PolicymakerAnalyticsSummary,
  PrivateReviewItem,
  StudioEducationalItem,
  SuppressedBucketItem,
} from "@/types/phase5";
import {
  DonutChartCard,
  MonthlyTrendChartCard,
  RankedBarChartCard,
  RegionalGapMatrixCard,
  RegionalSafetyChartCard,
} from "./policymaker-charts";

const samples = {
  q4: {
    rate: 68,
    hours: 30,
    needs: [
      ["Legal", 42],
      ["Health", 31],
      ["Psychosocial", 18],
      ["Protection", null],
    ],
    barriers: [
      ["Distance", 28],
      ["Language", 21],
      ["Cost", 17],
      ["Privacy", null],
    ],
  },
  q3: {
    rate: 61,
    hours: 36,
    needs: [
      ["Legal", 35],
      ["Health", 29],
      ["Psychosocial", 16],
      ["Protection", null],
    ],
    barriers: [
      ["Distance", 25],
      ["Language", 19],
      ["Cost", 14],
      ["Privacy", null],
    ],
  },
} as const;

export function PartnerTools({ page }: { page: string }) {
  if (page === "insights") return <InsightsPanel />;
  if (page === "moderation") return <ModerationPanel />;
  return <StudioPanel />;
}

type PolicySection = "all" | "needs" | "safety" | "equity" | "trends";

function summaryToCsv(summary: PolicymakerAnalyticsSummary): string {
  const lines: string[] = [
    ["section", "label", "metric", "value", "suppressed"].join(","),
  ];
  const pushRow = (
    section: string,
    label: string,
    metric: string,
    val: string | number | null | undefined,
    suppressed = false,
  ) => {
    const safe = (v: string) => `"${v.replaceAll('"', '""')}"`;
    lines.push(
      [
        safe(section),
        safe(label),
        safe(metric),
        val === null || val === undefined ? "" : String(val),
        suppressed ? "true" : "false",
      ].join(","),
    );
  };

  if (summary.platform_overview) {
    for (const [k, v] of Object.entries(summary.platform_overview)) {
      pushRow("platform_overview", k, "value", v, false);
    }
  }
  const bucketLists: Array<[string, SuppressedBucketItem[] | undefined]> = [
    ["requests_by_help_category", summary.requests_by_help_category],
    ["directory_by_region", summary.directory_by_region],
    ["assistance_requests_by_region", summary.assistance_requests_by_region],
    ["reported_missing_services", summary.reported_missing_services],
    ["reported_accessibility_issues", summary.reported_accessibility_issues],
    ["self_assessment_bands", summary.self_assessment_bands],
    ["safety_events_by_type", summary.safety_events_by_type],
    ["safety_trigger_methods", summary.safety_trigger_methods],
    ["users_by_language", summary.users_by_language],
  ];
  for (const [sec, list] of bucketLists) {
    for (const item of list ?? []) {
      pushRow(sec, item.label, "count", item.count, item.suppressed);
    }
  }
  for (const r of summary.safety_by_region ?? []) {
    pushRow("safety_by_region", r.region, "total_count", r.total_count, r.total_count === null);
    pushRow("safety_by_region", r.region, "sos_count", r.sos_count, r.sos_count === null);
    pushRow("safety_by_region", r.region, "duress_count", r.duress_count, r.duress_count === null);
  }
  return lines.join("\n");
}

function InsightsPanel() {
  const tr = useUiTranslation();
  const { user } = useAuth();
  const userIsGuest = user?.isGuest ?? false;
  const isPolicymaker = Boolean(
    user?.roles?.some((r) => ["policymaker", "admin"].includes(r)),
  );

  const [summary, setSummary] = useState<PolicymakerAnalyticsSummary | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [timeframe, setTimeframe] = useState<AnalyticsPeriodOption>("all");
  const [section, setSection] = useState<PolicySection>("all");
  const [period, setPeriod] = useState<"q4" | "q3">("q4");

  useEffect(() => {
    const controller = new AbortController();
    if (userIsGuest || !isPolicymaker) {
      queueMicrotask(() => setLoaded(true));
      return () => controller.abort();
    }
    queueMicrotask(() => setRefreshing(true));
    apiClient.insights
      .get(timeframe, { signal: controller.signal })
      .then((res) => {
        if (!controller.signal.aborted) {
          setSummary(res.summary);
          setLoaded(true);
          setRefreshing(false);
        }
      })
      .catch(() => {
        if (!controller.signal.aborted) {
          setLoaded(true);
          setRefreshing(false);
        }
      });
    return () => controller.abort();
  }, [isPolicymaker, timeframe, userIsGuest]);

  if (!loaded) return <Skeleton />;

  if (summary) {
    const ov = summary.platform_overview;
    const k = summary.suppression_threshold;
    const show = (target: Exclude<PolicySection, "all">) =>
      section === "all" || section === target;

    return (
      <>
        <Title
          title={tr("Policymaker insights")}
          description={tr(
            "Privacy-preserving analytics across GBV support demand, safety triggers, regional service equity, and user reach.",
          )}
        />
        <Notice>
          {summary.limitations} ({tr("Suppression threshold")}: {k}) · {summary.reporting_period}
        </Notice>

        <div className="section-row">
          <label className="field">
            {tr("Reporting window")}
            <select
              className="input"
              value={timeframe}
              disabled={refreshing}
              onChange={(e) => setTimeframe(e.target.value as AnalyticsPeriodOption)}
            >
              <option value="all">{tr("All time (cumulative)")}</option>
              <option value="30d">{tr("Last 30 days")}</option>
              <option value="90d">{tr("Last 90 days")}</option>
              <option value="1y">{tr("Last 12 months")}</option>
            </select>
          </label>
          <div className="action-row">
            <Button
              variant="secondary"
              onClick={() =>
                download(
                  `adey-policymaker-analytics-${timeframe}.json`,
                  JSON.stringify(summary, null, 2),
                  "application/json",
                )
              }
            >
              {tr("Export analytics JSON")}
            </Button>
            <Button
              variant="quiet"
              onClick={() =>
                download(
                  `adey-policymaker-analytics-${timeframe}.csv`,
                  summaryToCsv(summary),
                  "text/csv",
                )
              }
            >
              {tr("Export CSV")}
            </Button>
          </div>
        </div>

        <nav className="feature-tabs" aria-label={tr("Policymaker analytics sections")}>
          {(
            [
              ["all", tr("All insights")],
              ["needs", tr("Needs & GBV overview")],
              ["safety", tr("Safety (SOS & Duress)")],
              ["equity", tr("Regional equity & quality")],
              ["trends", tr("Reach & trends")],
            ] as const
          ).map(([tabKey, label]) => (
            <button
              key={tabKey}
              type="button"
              className={`inst-tab-btn${section === tabKey ? " active" : ""}`}
              onClick={() => setSection(tabKey)}
            >
              {label}
            </button>
          ))}
        </nav>

        {ov && (
          <div className="policy-kpi-grid">
            <Card className="policy-kpi-card">
              <span className="eyebrow">{tr("Registered accounts")}</span>
              <strong className="metric">{ov.total_registered_users}</strong>
              <p className="field-hint">
                {ov.general_users} {tr("community users")} ·{" "}
                {ov.verified_organizations + ov.verified_professionals} {tr("partners")}
              </p>
            </Card>
            <Card className="policy-kpi-card">
              <span className="eyebrow">{tr("Actively engaged (30d)")}</span>
              <strong className="metric">{ov.actively_engaged_users_30d}</strong>
              <p className="field-hint">
                {ov.engagement_rate_30d_pct}% {tr("of accounts")} · {ov.actively_engaged_users_7d}{" "}
                {tr("active in 7d")}
              </p>
            </Card>
            <Card className="policy-kpi-card">
              <span className="eyebrow">{tr("Verified reach")}</span>
              <strong className="metric">{ov.fayda_verified_users}</strong>
              <p className="field-hint">
                {tr("Fayda-verified")} · {ov.verified_organizations} {tr("orgs")} ·{" "}
                {ov.verified_professionals} {tr("specialists")}
              </p>
            </Card>
            <Card className="policy-kpi-card">
              <span className="eyebrow">{tr("Anonymous guest visits")}</span>
              <strong className="metric">{ov.guest_sessions_issued}</strong>
              <p className="field-hint">{tr("Zero-PII guest access sessions")}</p>
            </Card>
            <Card className="policy-kpi-card">
              <span className="eyebrow">{tr("Support requests")}</span>
              <strong className="metric">{ov.total_assistance_requests}</strong>
              <p className="field-hint">
                {ov.acknowledged_rate_pct}% {tr("acknowledged")}
                {ov.median_response_hours !== null && ov.median_response_hours !== undefined
                  ? ` · ${ov.median_response_hours} h ${tr("median response")}`
                  : ""}
              </p>
            </Card>
            <Card className="policy-kpi-card">
              <span className="eyebrow">{tr("Safety triggers")}</span>
              <strong className="metric">{ov.total_safety_events}</strong>
              <p className="field-hint">
                {ov.total_sos_events} {tr("SOS")} · {ov.total_duress_events} {tr("Duress")}
              </p>
            </Card>
          </div>
        )}

        {show("needs") && (
          <section className="feature-section">
            <div className="feature-columns">
              <DonutChartCard
                title={tr("Support requested by GBV & help type")}
                subtitle={tr(
                  "Synthesized from non-identifying support categories (never encrypted notes).",
                )}
                rows={summary.requests_by_help_category ?? []}
                suppressionThreshold={k}
              />
              <DonutChartCard
                title={tr("Self-assessment reflection bands")}
                subtitle={tr("Opt-in relationship safety self-reflection outcomes saved with consent.")}
                rows={summary.self_assessment_bands}
                suppressionThreshold={k}
              />
              <DonutChartCard
                title={tr("Saved resource & guide demand")}
                subtitle={tr("Topics most bookmarked by users across the resource library.")}
                rows={summary.resource_demand_by_category ?? []}
                suppressionThreshold={k}
              />
              <RankedBarChartCard
                title={tr("Assistance request resolution funnel")}
                subtitle={tr("Pipeline stage distribution from submission to closure.")}
                rows={summary.assistance_status_funnel ?? []}
                accentColor="#5a8474"
              />
            </div>
          </section>
        )}

        {show("safety") && (
          <section className="feature-section">
            <RegionalSafetyChartCard
              rows={summary.safety_by_region ?? []}
              suppressionThreshold={k}
            />
            <div className="feature-columns" style={{ marginTop: "18px" }}>
              <DonutChartCard
                title={tr("SOS vs. Stealth Duress split")}
                subtitle={tr("Discreet duress activations indicate coerced or monitored situations.")}
                rows={summary.safety_events_by_type ?? []}
                suppressionThreshold={k}
              />
              <DonutChartCard
                title={tr("Safety trigger methods")}
                subtitle={tr("Button vs. voice phrase vs. device shake activation usage.")}
                rows={summary.safety_trigger_methods ?? []}
                suppressionThreshold={k}
              />
              <RankedBarChartCard
                title={tr("Alert lifecycle & resolution outcomes")}
                rows={summary.safety_events_by_status ?? []}
                accentColor="#b4434e"
              />
              <RankedBarChartCard
                title={tr("Alert dispatch reach by channel")}
                subtitle={tr("Trusted contacts, nearby responders, and 24h helpline relays.")}
                rows={summary.alert_deliveries_by_recipient ?? []}
                accentColor="#c6934b"
              />
            </div>
            {ov && (
              <Card>
                <h2>{tr("Proactive safety preparedness adoption")}</h2>
                <div className="reading-grid">
                  <div>
                    <strong className="metric">{ov.camouflage_enabled_pct}%</strong>
                    <p className="field-hint">{tr("Accounts with period-tracker camouflage enabled")}</p>
                  </div>
                  <div>
                    <strong className="metric">{ov.duress_pin_configured_pct}%</strong>
                    <p className="field-hint">{tr("Accounts with a dedicated Duress PIN configured")}</p>
                  </div>
                  <div>
                    <strong className="metric">{ov.organizations_accepting_requests}</strong>
                    <p className="field-hint">{tr("Verified partner organizations open for direct intake")}</p>
                  </div>
                </div>
              </Card>
            )}
          </section>
        )}

        {show("equity") && (
          <section className="feature-section">
            <RegionalGapMatrixCard rows={summary.regional_supply_vs_demand ?? []} />
            <div className="feature-columns" style={{ marginTop: "18px" }}>
              <RankedBarChartCard
                title={tr("Verified directory by region")}
                rows={summary.directory_by_region}
                translateLabels={false}
                accentColor="#5a8474"
              />
              <RankedBarChartCard
                title={tr("Assistance requests by region")}
                rows={summary.assistance_requests_by_region}
                translateLabels={false}
                accentColor="#80516b"
              />
              <RankedBarChartCard
                title={tr("Reported missing services")}
                rows={summary.reported_missing_services}
                accentColor="#b87654"
              />
              <RankedBarChartCard
                title={tr("Reported accessibility issues")}
                rows={summary.reported_accessibility_issues}
                accentColor="#5b6f93"
              />
            </div>
          </section>
        )}

        {show("trends") && (
          <section className="feature-section">
            <MonthlyTrendChartCard
              points={summary.monthly_trends ?? []}
              suppressionThreshold={k}
            />
            <div className="feature-columns" style={{ marginTop: "18px" }}>
              <DonutChartCard
                title={tr("User language preferences")}
                subtitle={tr("Preferred language distribution to guide localized guide investments.")}
                rows={summary.users_by_language ?? []}
                suppressionThreshold={k}
              />
              <DonutChartCard
                title={tr("Verified specialist mix")}
                subtitle={tr("Active consultation capacity across legal, medical, and psychosocial specialties.")}
                rows={summary.professionals_by_specialty ?? []}
                suppressionThreshold={k}
              />
            </div>
            {ov && (
              <Card>
                <h2>{tr("Prevention, consultation & community reach")}</h2>
                <div className="reading-grid">
                  <div>
                    <strong className="metric">{ov.consultation_chats_total}</strong>
                    <p className="field-hint">{tr("Specialist & organization support chats")}</p>
                  </div>
                  <div>
                    <strong className="metric">{ov.group_sessions_total}</strong>
                    <p className="field-hint">{tr("Facilitated group support sessions")}</p>
                  </div>
                  <div>
                    <strong className="metric">{ov.walking_buddy_matches_total}</strong>
                    <p className="field-hint">{tr("Verified Walking Buddy companion matches")}</p>
                  </div>
                </div>
              </Card>
            )}
          </section>
        )}
      </>
    );
  }

  const s = samples[period];
  const total = s.needs.reduce((n, [, count]) => n + (count ?? 0), 0);
  const sampleNeedsBuckets: SuppressedBucketItem[] = s.needs.map(([label, count]) => ({
    label,
    count,
    suppressed: count === null,
  }));
  const sampleBarrierBuckets: SuppressedBucketItem[] = s.barriers.map(([label, count]) => ({
    label,
    count,
    suppressed: count === null,
  }));
  return (
    <>
      <Title
        title={tr("Policymaker insights")}
        description={tr("Explore where access to support could improve.")}
      />
      <Notice>
        {tr(
          "Live policymaker statistics require policymaker or administrator access. Below is an illustrative synthetic sample dataset with groups smaller than 10 suppressed.",
        )}
      </Notice>
      <div className="section-row">
        <label className="field">
          {tr("Sample period")}
          <select
            className="input"
            value={period}
            onChange={(e) => setPeriod(e.target.value as "q4" | "q3")}
          >
            <option value="q4">{tr("Q4 2026 · sample")}</option>
            <option value="q3">{tr("Q3 2026 · sample")}</option>
          </select>
        </label>
        <Button
          variant="secondary"
          onClick={() =>
            download(
              "adey-synthetic-policy-summary.json",
              JSON.stringify(
                {
                  synthetic: true,
                  period,
                  minimumGroup: 10,
                  publishedRequests: total,
                  ...s,
                },
                null,
                2,
              ),
            )
          }
        >
          {tr("Export synthetic summary")}
        </Button>
      </div>
      <div className="reading-grid">
        <Card>
          <strong className="metric">{total}</strong>
          <p>{tr("Requests in published sample groups")}</p>
        </Card>
        <Card>
          <strong className="metric">{s.rate}%</strong>
          <p>{tr("Sample acknowledged within 48 hours")}</p>
        </Card>
        <Card>
          <strong className="metric">{s.hours} h</strong>
          <p>{tr("Sample median first response")}</p>
        </Card>
      </div>
      <div className="feature-columns">
        <DonutChartCard
          title={tr("Needs")}
          rows={sampleNeedsBuckets}
          suppressionThreshold={10}
          translateLabels={false}
        />
        <RankedBarChartCard
          title={tr("Access barriers")}
          rows={sampleBarrierBuckets}
          translateLabels={false}
        />
      </div>
    </>
  );
}

function ModerationPanel() {
  const tr = useUiTranslation();
  const { user } = useAuth();
  const isModerator = Boolean(
    user?.roles?.some((r) => ["moderator", "admin"].includes(r)),
  );
  const [cases, setCases] = useState<ModerationCaseItem[] | null>(null);
  const [escalated, setEscalated] = useState<PrivateReviewItem[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadQueue = useCallback(
    async (signal?: AbortSignal) => {
      if (!isModerator) {
        setCases([]);
        return;
      }
      try {
        const res = await apiClient.moderation.list({ signal });
        if (!signal?.aborted) {
          setCases(res.cases);
          setEscalated(res.escalatedReviews);
          setError(null);
        }
      } catch (err) {
        if (!signal?.aborted) {
          setCases([]);
          setError(
            err instanceof ApiError
              ? tr.label(err.code)
              : tr("Could not load moderation queue."),
          );
        }
      }
    },
    [isModerator, tr],
  );

  useEffect(() => {
    const controller = new AbortController();
    queueMicrotask(() => {
      void loadQueue(controller.signal);
    });
    return () => controller.abort();
  }, [loadQueue]);

  async function resolveCase(
    caseId: string,
    resolution: "no_action" | "hide_content" | "warn" | "suspend_7d",
  ) {
    setBusy(true);
    setError(null);
    try {
      const res = await apiClient.moderation.resolve(caseId, {
        resolution,
        applyStrike: resolution === "warn" || resolution === "suspend_7d",
      });
      setCases((prev) =>
        (prev ?? []).map((item) => (item.id === caseId ? res.moderationCase : item)),
      );
      setNotice(tr("Moderation decision recorded."));
    } catch (err) {
      setError(
        err instanceof ApiError ? tr.label(err.code) : tr("Could not resolve case."),
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <Title
        title={tr("Moderation & feedback")}
        description={tr("Human review queue for reported community content and escalated issues.")}
      />
      <Notice>
        {tr(
          "Automated advisory flags never hide posts permanently on their own; trained moderators review context before acting.",
        )}
      </Notice>
      {error && <Alert>{error}</Alert>}
      {notice && (
        <p className="status-pill" role="status">
          {notice}
        </p>
      )}
      {!isModerator ? (
        <Card>
          <p>
            {tr(
              "Access to the moderation queue requires a moderator or administrator account.",
            )}
          </p>
          <Go page="circles">{tr("Browse circles")}</Go>
        </Card>
      ) : cases === null ? (
        <Skeleton />
      ) : (
        <>
          {!cases.length ? (
            <Empty>{tr("No moderation cases in the queue right now.")}</Empty>
          ) : (
            cases.map((c) => (
              <Card key={c.id}>
                <span className="eyebrow">
                  {tr.label(c.target_type)} · {tr.label(c.status)} ({c.priority})
                </span>
                <p className="field-hint">
                  {c.reports.map((r) => tr.label(r.reason)).join(", ") || tr("System review")}
                </p>
                {c.status !== "resolved" && (
                  <div className="action-row">
                    <Button
                      variant="quiet"
                      disabled={busy}
                      onClick={() => void resolveCase(c.id, "no_action")}
                    >
                      {tr("Dismiss")}
                    </Button>
                    <Button
                      variant="secondary"
                      disabled={busy}
                      onClick={() => void resolveCase(c.id, "hide_content")}
                    >
                      {tr("Hide content")}
                    </Button>
                    <Button
                      variant="primary"
                      disabled={busy}
                      onClick={() => void resolveCase(c.id, "warn")}
                    >
                      {tr("Warn + strike")}
                    </Button>
                  </div>
                )}
              </Card>
            ))
          )}
          {escalated.length > 0 && (
            <Card>
              <h2>{tr("Escalated institutional feedback")}</h2>
              {escalated.map((rev) => (
                <div key={rev.id} className="reply-item">
                  <p>
                    {tr("Quality")}: {rev.service_quality_score}/5 · {tr("Accessibility")}:{" "}
                    {rev.accessibility_score}/5
                  </p>
                  {rev.comment_sanitized && <p>{rev.comment_sanitized}</p>}
                </div>
              ))}
            </Card>
          )}
        </>
      )}
    </>
  );
}

function StudioPanel() {
  const tr = useUiTranslation();
  const { user } = useAuth();
  const userIsGuest = user?.isGuest ?? false;
  const isPro = Boolean(user?.roles?.includes("verified_professional"));
  const isReviewer = Boolean(
    user?.roles?.some((r) => ["human_verifier", "moderator", "admin"].includes(r)),
  );

  const [published, setPublished] = useState<StudioEducationalItem[] | null>(null);
  const [queue, setQueue] = useState<StudioEducationalItem[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadStudio = useCallback(
    async (signal?: AbortSignal) => {
      if (userIsGuest) {
        setPublished([]);
        return;
      }
      try {
        const res = await apiClient.institutions.studioList({ signal });
        if (!signal?.aborted) {
          setPublished(res.published);
          setQueue(res.reviewQueue);
          setError(null);
        }
      } catch (err) {
        if (!signal?.aborted) {
          setPublished([]);
          setError(
            err instanceof ApiError
              ? tr.label(err.code)
              : tr("Could not load publishing studio."),
          );
        }
      }
    },
    [tr, userIsGuest],
  );

  useEffect(() => {
    const controller = new AbortController();
    queueMicrotask(() => {
      void loadStudio(controller.signal);
    });
    return () => controller.abort();
  }, [loadStudio]);

  async function submitArticle(form: HTMLFormElement) {
    const fd = new FormData(form);
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const res = await apiClient.institutions.createEducational({
        mediaType: value(fd, "mediaType") as "article" | "blog" | "video_link" | "guide",
        title: value(fd, "title"),
        summary: value(fd, "summary"),
        body: value(fd, "body"),
        mediaUrl: value(fd, "mediaUrl") || null,
        tags: value(fd, "topicTag") ? [value(fd, "topicTag")] : [],
      });
      setQueue((prev) => [res.item, ...prev]);
      form.reset();
      setNotice(tr("Educational article submitted for verifier review."));
    } catch (err) {
      setError(
        err instanceof ApiError ? tr.label(err.code) : tr("Could not submit article."),
      );
    } finally {
      setBusy(false);
    }
  }

  async function reviewArticle(
    contentId: string,
    decision: "approved" | "needs_correction",
  ) {
    setBusy(true);
    setError(null);
    try {
      await apiClient.institutions.reviewEducational(contentId, decision);
      setNotice(
        decision === "approved"
          ? tr("Educational content published.")
          : tr("Correction requested."),
      );
      await loadStudio();
    } catch (err) {
      setError(
        err instanceof ApiError ? tr.label(err.code) : tr("Could not review content."),
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <Title
        title={tr("Professional publishing")}
        description={tr("Submit and review educational guidance from verified professionals.")}
      />
      <Notice>
        {tr(
          "Verified professionals submit articles and guides into a human editorial review queue before publication.",
        )}
      </Notice>
      {error && <Alert>{error}</Alert>}
      {notice && (
        <p className="status-pill" role="status">
          {notice}
        </p>
      )}
      {!isPro && (
        <Card>
          <p>
            {tr(
              "To publish educational materials, apply for professional verification in My Space.",
            )}
          </p>
          <Go page="verification">{tr("Verification")}</Go>
        </Card>
      )}
      {isPro && (
        <Card>
          <h2>{tr("Submit educational content")}</h2>
          <form
            className="feature-form"
            onSubmit={(e) => {
              e.preventDefault();
              void submitArticle(e.currentTarget);
            }}
          >
            <fieldset disabled={busy}>
              <Field name="title" label={tr("Title")} required maxLength={200} />
              <label className="field">
                {tr("Content type")}
                <select className="input" name="mediaType" defaultValue="blog">
                  <option value="blog">{tr("Blog")}</option>
                  <option value="article">{tr("Article")}</option>
                  <option value="guide">{tr("Guide")}</option>
                  <option value="video_link">{tr("Video link")}</option>
                </select>
              </label>
              <label className="field">
                {tr("Topic")}
                <select className="input" name="topicTag" defaultValue="body">
                  <option value="body">{tr("My body")}</option>
                  <option value="mind">{tr("My wellbeing")}</option>
                  <option value="relationships">{tr("Relationships")}</option>
                  <option value="life">{tr("Everyday life")}</option>
                </select>
              </label>
              <Field name="summary" label={tr("Short summary")} required maxLength={500} />
              <label className="field">
                {tr("Article body")}
                <textarea className="input" name="body" rows={5} required maxLength={10000} />
              </label>
              <Field name="mediaUrl" label={tr("Reference URL (optional)")} type="url" />
              <Button type="submit" loading={busy}>
                {tr("Submit for review")}
              </Button>
            </fieldset>
          </form>
        </Card>
      )}

      {isReviewer && queue.length > 0 && (
        <Card>
          <h2>{tr("Editorial review queue")}</h2>
          {queue.map((item) => (
            <div key={item.id} className="reply-item">
              <span className="eyebrow">
                {tr.label(item.media_type)} · {tr.label(item.status)}
              </span>
              <h3>{item.title.text}</h3>
              <p>{item.summary.text}</p>
              <div className="action-row">
                <Button
                  variant="primary"
                  disabled={busy}
                  onClick={() => void reviewArticle(item.id, "approved")}
                >
                  {tr("Approve & publish")}
                </Button>
                <Button
                  variant="quiet"
                  disabled={busy}
                  onClick={() => void reviewArticle(item.id, "needs_correction")}
                >
                  {tr("Request correction")}
                </Button>
              </div>
            </div>
          ))}
        </Card>
      )}

      <Card>
        <h2>{tr("Published educational library")}</h2>
        {published === null ? (
          <Skeleton />
        ) : !published.length ? (
          <Empty>{tr("No published educational items yet.")}</Empty>
        ) : (
          published.map((item) => (
            <div key={item.id} className="reply-item">
              <span className="eyebrow">
                {item.author_pseudonym} · {item.author_specialty}
              </span>
              <h3>{item.title.text}</h3>
              <p>{item.summary.text}</p>
            </div>
          ))
        )}
      </Card>
    </>
  );
}
