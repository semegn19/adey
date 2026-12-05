"use client";

import { useId, useState } from "react";
import { useUiTranslation } from "@/context/LocaleContext";
import { Card } from "@/components/ui/card";
import type {
  MonthlyTrendPointItem,
  RegionalGapBucketItem,
  RegionalSafetyBucketItem,
  SuppressedBucketItem,
} from "@/types/phase5";
import { Empty } from "./shared";

const CHART_PALETTE = [
  "#80516b",
  "#c6934b",
  "#5a8474",
  "#b66d7c",
  "#5b6f93",
  "#9b6c94",
  "#b87654",
  "#73855d",
  "#6f778c",
  "#9d8075",
  "#88788a",
] as const;

function polarToCartesian(cx: number, cy: number, r: number, angleDeg: number) {
  const rad = ((angleDeg - 90) * Math.PI) / 180;
  return {
    x: cx + r * Math.cos(rad),
    y: cy + r * Math.sin(rad),
  };
}

function arcPath(
  cx: number,
  cy: number,
  outerR: number,
  innerR: number,
  startDeg: number,
  endDeg: number,
) {
  const safeEnd = endDeg - startDeg >= 359.9 ? startDeg + 359.8 : endDeg;
  const large = safeEnd - startDeg > 180 ? 1 : 0;
  const oStart = polarToCartesian(cx, cy, outerR, safeEnd);
  const oEnd = polarToCartesian(cx, cy, outerR, startDeg);
  const iStart = polarToCartesian(cx, cy, innerR, safeEnd);
  const iEnd = polarToCartesian(cx, cy, innerR, startDeg);
  return [
    `M ${oStart.x.toFixed(2)} ${oStart.y.toFixed(2)}`,
    `A ${outerR} ${outerR} 0 ${large} 0 ${oEnd.x.toFixed(2)} ${oEnd.y.toFixed(2)}`,
    `L ${iEnd.x.toFixed(2)} ${iEnd.y.toFixed(2)}`,
    `A ${innerR} ${innerR} 0 ${large} 1 ${iStart.x.toFixed(2)} ${iStart.y.toFixed(2)}`,
    "Z",
  ].join(" ");
}

export function DonutChartCard({
  title,
  subtitle,
  rows,
  suppressionThreshold,
  translateLabels = true,
}: {
  title: string;
  subtitle?: string;
  rows: SuppressedBucketItem[];
  suppressionThreshold: number;
  translateLabels?: boolean;
}) {
  const tr = useUiTranslation();
  const titleId = useId();
  const [activeLabel, setActiveLabel] = useState<string | null>(null);

  const visibleRows = rows.filter((r) => !r.suppressed && (r.count ?? 0) > 0);
  const suppressedRows = rows.filter((r) => r.suppressed || r.count === null);
  const total = visibleRows.reduce((sum, r) => sum + (r.count ?? 0), 0);

  const slices = visibleRows.reduce<
    Array<{
      key: string;
      label: string;
      value: number;
      pct: number;
      color: string;
      path: string;
      endDeg: number;
    }>
  >((acc, row, idx) => {
    const value = row.count ?? 0;
    const sweep = total > 0 ? (value / total) * 360 : 0;
    const startDeg = acc.length > 0 ? acc[acc.length - 1].endDeg : 0;
    const endDeg = startDeg + sweep;
    acc.push({
      key: row.label,
      label: translateLabels ? tr.label(row.label) : row.label,
      value,
      pct: total > 0 ? Math.round((value / total) * 1000) / 10 : 0,
      color: CHART_PALETTE[idx % CHART_PALETTE.length],
      path: arcPath(110, 110, 92, 54, startDeg, endDeg),
      endDeg,
    });
    return acc;
  }, []);

  const activeSlice = slices.find((s) => s.key === activeLabel) ?? null;

  return (
    <Card>
      <h2 id={titleId}>{title}</h2>
      {subtitle && <p className="field-hint">{subtitle}</p>}
      {visibleRows.length === 0 && suppressedRows.length === 0 ? (
        <Empty>{tr("No aggregated records in this bucket yet.")}</Empty>
      ) : visibleRows.length === 0 ? (
        <Empty>
          {tr("All categories have fewer than {k} records and are suppressed for privacy.").replace(
            "{k}",
            String(suppressionThreshold),
          )}
        </Empty>
      ) : (
        <div className="policy-donut-wrap">
          <svg
            className="policy-donut-svg"
            viewBox="0 0 220 220"
            role="img"
            aria-labelledby={titleId}
          >
            {slices.map((slice) => {
              const dimmed = activeLabel !== null && activeLabel !== slice.key;
              return (
                <path
                  key={slice.key}
                  d={slice.path}
                  fill={slice.color}
                  opacity={dimmed ? 0.38 : 1}
                  tabIndex={0}
                  onMouseEnter={() => setActiveLabel(slice.key)}
                  onMouseLeave={() => setActiveLabel(null)}
                  onFocus={() => setActiveLabel(slice.key)}
                  onBlur={() => setActiveLabel(null)}
                >
                  <title>
                    {slice.label}: {slice.value} ({slice.pct}%)
                  </title>
                </path>
              );
            })}
            <text x="110" y="103" textAnchor="middle" className="policy-donut-total">
              {activeSlice ? activeSlice.value : total}
            </text>
            <text x="110" y="123" textAnchor="middle" className="policy-donut-caption">
              {activeSlice ? `${activeSlice.pct}%` : tr("Published total")}
            </text>
          </svg>

          <ul className="policy-legend">
            {slices.map((slice) => (
              <li
                key={slice.key}
                className={activeLabel === slice.key ? "is-active" : undefined}
                onMouseEnter={() => setActiveLabel(slice.key)}
                onMouseLeave={() => setActiveLabel(null)}
              >
                <span className="policy-dot" style={{ backgroundColor: slice.color }} />
                <span className="policy-legend-label">{slice.label}</span>
                <strong>
                  {slice.value} ({slice.pct}%)
                </strong>
              </li>
            ))}
          </ul>
        </div>
      )}
      {suppressedRows.length > 0 && (
        <p className="policy-suppressed-note">
          {tr("Suppressed categories (< {k}):").replace(
            "{k}",
            String(suppressionThreshold),
          )}{" "}
          {suppressedRows
            .map((r) => (translateLabels ? tr.label(r.label) : r.label))
            .join(", ")}
        </p>
      )}
    </Card>
  );
}

export function RankedBarChartCard({
  title,
  subtitle,
  rows,
  translateLabels = true,
  accentColor = "#80516b",
}: {
  title: string;
  subtitle?: string;
  rows: SuppressedBucketItem[];
  translateLabels?: boolean;
  accentColor?: string;
}) {
  const tr = useUiTranslation();
  const sorted = [...rows].sort((a, b) => (b.count ?? -1) - (a.count ?? -1));
  const maxCount = Math.max(1, ...sorted.map((r) => r.count ?? 0));
  const total = sorted.reduce((sum, r) => sum + (r.count ?? 0), 0);

  return (
    <Card>
      <h2>{title}</h2>
      {subtitle && <p className="field-hint">{subtitle}</p>}
      {sorted.length === 0 ? (
        <Empty>{tr("No aggregated records in this bucket yet.")}</Empty>
      ) : (
        <div className="policy-rank-list">
          {sorted.map((row) => {
            const label = translateLabels ? tr.label(row.label) : row.label;
            const suppressed = row.suppressed || row.count === null;
            const pct = !suppressed && maxCount > 0 ? ((row.count ?? 0) / maxCount) * 100 : 0;
            const share = !suppressed && total > 0 ? Math.round(((row.count ?? 0) / total) * 100) : 0;
            return (
              <div key={row.label} className="policy-rank-row">
                <div className="policy-rank-head">
                  <span>{label}</span>
                  <strong>
                    {suppressed ? (
                      <span className="policy-suppressed-pill">{tr("Suppressed")}</span>
                    ) : (
                      `${row.count} (${share}%)`
                    )}
                  </strong>
                </div>
                <div className="policy-track" aria-hidden="true">
                  <div
                    className="policy-fill"
                    style={{
                      width: `${suppressed ? 0 : Math.max(4, pct)}%`,
                      backgroundColor: accentColor,
                    }}
                  />
                </div>
              </div>
            );
          })}
        </div>
      )}
    </Card>
  );
}

export function RegionalSafetyChartCard({
  rows,
  suppressionThreshold,
}: {
  rows: RegionalSafetyBucketItem[];
  suppressionThreshold: number;
}) {
  const tr = useUiTranslation();
  const sorted = [...rows].sort((a, b) => (b.total_count ?? -1) - (a.total_count ?? -1));
  const maxTotal = Math.max(1, ...sorted.map((r) => r.total_count ?? 0));

  return (
    <Card>
      <h2>{tr("SOS & Duress triggers per region")}</h2>
      <p className="field-hint">
        {tr(
          "Coarse macro-region counts only. Sub-counts smaller than {k} are hidden to protect caller privacy.",
        ).replace("{k}", String(suppressionThreshold))}
      </p>
      {sorted.length === 0 ? (
        <Empty>{tr("No safety triggers recorded in this period yet.")}</Empty>
      ) : (
        <>
          <div className="policy-inline-legend">
            <span>
              <i className="policy-dot" style={{ backgroundColor: "#b4434e" }} />
              {tr("SOS alert")}
            </span>
            <span>
              <i className="policy-dot" style={{ backgroundColor: "#c6934b" }} />
              {tr("Stealth duress")}
            </span>
            <span>
              <i className="policy-dot" style={{ backgroundColor: "#97738b" }} />
              {tr("Combined total (split suppressed)")}
            </span>
          </div>
          <div className="policy-rank-list">
            {sorted.map((row) => {
              const totalHidden = row.total_count === null;
              const splitHidden = row.suppressed && !totalHidden;
              const total = row.total_count ?? 0;
              const sosWidth =
                !totalHidden && !splitHidden && maxTotal > 0
                  ? ((row.sos_count ?? 0) / maxTotal) * 100
                  : 0;
              const duressWidth =
                !totalHidden && !splitHidden && maxTotal > 0
                  ? ((row.duress_count ?? 0) / maxTotal) * 100
                  : 0;
              const combinedWidth =
                splitHidden && maxTotal > 0 ? (total / maxTotal) * 100 : 0;

              return (
                <div key={row.region} className="policy-rank-row">
                  <div className="policy-rank-head">
                    <span>{row.region}</span>
                    <strong>
                      {totalHidden ? (
                        <span className="policy-suppressed-pill">{tr("Suppressed")}</span>
                      ) : splitHidden ? (
                        <>
                          {total}{" "}
                          <span className="policy-suppressed-pill">
                            {tr("Split suppressed")}
                          </span>
                        </>
                      ) : (
                        `${total} (${row.sos_count ?? 0} ${tr("SOS")} / ${row.duress_count ?? 0} ${tr("Duress")})`
                      )}
                    </strong>
                  </div>
                  <div className="policy-stacked-track" aria-hidden="true">
                    {!totalHidden && !splitHidden && (
                      <>
                        {sosWidth > 0 && (
                          <div
                            className="policy-stack-seg"
                            style={{ width: `${sosWidth}%`, backgroundColor: "#b4434e" }}
                          />
                        )}
                        {duressWidth > 0 && (
                          <div
                            className="policy-stack-seg"
                            style={{ width: `${duressWidth}%`, backgroundColor: "#c6934b" }}
                          />
                        )}
                      </>
                    )}
                    {splitHidden && (
                      <div
                        className="policy-stack-seg"
                        style={{ width: `${combinedWidth}%`, backgroundColor: "#97738b" }}
                      />
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        </>
      )}
    </Card>
  );
}

export function RegionalGapMatrixCard({
  rows,
}: {
  rows: RegionalGapBucketItem[];
}) {
  const tr = useUiTranslation();

  return (
    <Card>
      <h2>{tr("Regional service supply vs. demand & quality")}</h2>
      <p className="field-hint">
        {tr(
          "Compare verified partner facilities against assistance requests and anonymous review scores per region.",
        )}
      </p>
      {rows.length === 0 ? (
        <Empty>{tr("No regional coverage records yet.")}</Empty>
      ) : (
        <div className="policy-table-wrap">
          <table className="policy-table">
            <thead>
              <tr>
                <th>{tr("Region")}</th>
                <th>{tr("Partner orgs")}</th>
                <th>{tr("Service listings")}</th>
                <th>{tr("Requests")}</th>
                <th>{tr("Quality (1–5)")}</th>
                <th>{tr("Access (1–5)")}</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.region}>
                  <td>{r.region}</td>
                  <td>
                    {r.verified_orgs === null ? (
                      <span className="policy-suppressed-pill">{tr("Suppressed")}</span>
                    ) : (
                      r.verified_orgs
                    )}
                  </td>
                  <td>
                    {r.verified_listings === null ? (
                      <span className="policy-suppressed-pill">{tr("Suppressed")}</span>
                    ) : (
                      r.verified_listings
                    )}
                  </td>
                  <td>
                    {r.assistance_requests === null ? (
                      <span className="policy-suppressed-pill">{tr("Suppressed")}</span>
                    ) : (
                      r.assistance_requests
                    )}
                  </td>
                  <td>
                    {r.avg_quality_score !== null && r.avg_quality_score !== undefined ? (
                      `${r.avg_quality_score.toFixed(1)} / 5`
                    ) : (
                      <span className="policy-muted">—</span>
                    )}
                  </td>
                  <td>
                    {r.avg_accessibility_score !== null && r.avg_accessibility_score !== undefined ? (
                      `${r.avg_accessibility_score.toFixed(1)} / 5`
                    ) : (
                      <span className="policy-muted">—</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}

const TREND_SERIES = [
  { key: "new_users", labelKey: "New accounts", color: "#80516b" },
  { key: "assistance_requests", labelKey: "Support requests", color: "#5a8474" },
  { key: "consultation_chats", labelKey: "Consultations", color: "#5b6f93" },
  { key: "sos_events", labelKey: "SOS alerts", color: "#b4434e" },
  { key: "duress_events", labelKey: "Duress alerts", color: "#c6934b" },
] as const;

export function MonthlyTrendChartCard({
  points,
  suppressionThreshold,
}: {
  points: MonthlyTrendPointItem[];
  suppressionThreshold: number;
}) {
  const tr = useUiTranslation();
  const titleId = useId();
  const [hiddenKeys, setHiddenKeys] = useState<Record<string, boolean>>({});
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);

  if (points.length === 0) {
    return (
      <Card>
        <h2>{tr("6-month platform activity trends")}</h2>
        <Empty>{tr("No monthly trend points available yet.")}</Empty>
      </Card>
    );
  }

  const width = 620;
  const height = 210;
  const padL = 36;
  const padR = 18;
  const padT = 16;
  const padB = 34;
  const plotW = width - padL - padR;
  const plotH = height - padT - padB;

  const activeSeries = TREND_SERIES.filter((s) => !hiddenKeys[s.key]);
  const allValues: number[] = [];
  for (const pt of points) {
    for (const s of activeSeries) {
      const val = pt[s.key];
      if (typeof val === "number") allValues.push(val);
    }
  }
  const maxVal = Math.max(4, ...allValues);

  const xAt = (idx: number) =>
    points.length === 1 ? padL + plotW / 2 : padL + (idx / (points.length - 1)) * plotW;
  const yAt = (val: number) => padT + plotH - (val / maxVal) * plotH;

  function toggleSeries(key: string) {
    setHiddenKeys((prev) => ({ ...prev, [key]: !prev[key] }));
  }

  const activePoint = hoverIdx !== null ? points[hoverIdx] : null;

  return (
    <Card>
      <div className="section-row">
        <div>
          <h2 id={titleId}>{tr("6-month platform activity trends")}</h2>
          <p className="field-hint">
            {tr(
              "Monthly buckets only. Counts smaller than {k} in any month are suppressed.",
            ).replace("{k}", String(suppressionThreshold))}
          </p>
        </div>
        <div className="policy-trend-toggles">
          {TREND_SERIES.map((s) => {
            const off = Boolean(hiddenKeys[s.key]);
            return (
              <button
                key={s.key}
                type="button"
                className={`policy-toggle-chip${off ? " is-off" : ""}`}
                aria-pressed={!off}
                onClick={() => toggleSeries(s.key)}
              >
                <span className="policy-dot" style={{ backgroundColor: s.color }} />
                {tr(s.labelKey)}
              </button>
            );
          })}
        </div>
      </div>

      <svg
        className="policy-trend-svg"
        viewBox={`0 0 ${width} ${height}`}
        role="img"
        aria-labelledby={titleId}
      >
        {[0, 0.5, 1].map((ratio) => {
          const y = padT + plotH * (1 - ratio);
          const tickVal = Math.round(maxVal * ratio);
          return (
            <g key={ratio}>
              <line
                x1={padL}
                y1={y}
                x2={width - padR}
                y2={y}
                stroke="#e9dde2"
                strokeDasharray="3 3"
              />
              <text x={padL - 8} y={y + 4} textAnchor="end" className="policy-axis-label">
                {tickVal}
              </text>
            </g>
          );
        })}

        {points.map((pt, idx) => (
          <text
            key={pt.month}
            x={xAt(idx)}
            y={height - 10}
            textAnchor="middle"
            className="policy-axis-label"
          >
            {pt.month}
          </text>
        ))}

        {activeSeries.map((s) => {
          const coords = points
            .map((pt, idx) => {
              const v = pt[s.key];
              return typeof v === "number" ? { idx, x: xAt(idx), y: yAt(v), v } : null;
            })
            .filter((item): item is { idx: number; x: number; y: number; v: number } => item !== null);
          const polyPoints = coords.map((c) => `${c.x.toFixed(1)},${c.y.toFixed(1)}`).join(" ");
          return (
            <g key={s.key}>
              {coords.length >= 2 && (
                <polyline
                  fill="none"
                  stroke={s.color}
                  strokeWidth={2.5}
                  strokeLinejoin="round"
                  strokeLinecap="round"
                  points={polyPoints}
                />
              )}
              {coords.map((c) => (
                <circle
                  key={`${s.key}-${c.idx}`}
                  cx={c.x}
                  cy={c.y}
                  r={hoverIdx === c.idx ? 5.5 : 4}
                  fill={s.color}
                  stroke="#fffdf9"
                  strokeWidth={1.5}
                  onMouseEnter={() => setHoverIdx(c.idx)}
                  onMouseLeave={() => setHoverIdx(null)}
                >
                  <title>
                    {points[c.idx].month} · {tr(s.labelKey)}: {c.v}
                  </title>
                </circle>
              ))}
            </g>
          );
        })}
      </svg>

      {activePoint && (
        <div className="policy-hover-readout" role="status">
          <strong>{activePoint.month}</strong>
          {activeSeries.map((s) => {
            const v = activePoint[s.key];
            return (
              <span key={s.key}>
                {tr(s.labelKey)}: {v === null ? tr("Suppressed") : v}
              </span>
            );
          })}
        </div>
      )}
    </Card>
  );
}
