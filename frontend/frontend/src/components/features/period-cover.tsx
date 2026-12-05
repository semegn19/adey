"use client";
import { LocaleProvider, useLanguage, useUiTranslation } from "@/context/LocaleContext";
import { clearCoverCookie, consumeUnlockTarget } from "@/lib/camouflage";
import { formatFullDate, formatMonthYear, type Language } from "@/lib/i18n";
import { useEffect, useState, useSyncExternalStore } from "react";
import { Button } from "@/components/ui/button";
export function PeriodCover({ language }: { language: Language }) {
  return (
    <LocaleProvider language={language}>
      <CalendarContent />
    </LocaleProvider>
  );
}
const subscribe = () => () => {};
function CalendarContent() {
  const ready = useSyncExternalStore(subscribe, () => true, () => false);
  const language = useLanguage();
  const tr = useUiTranslation();
  useEffect(() => {
    document.documentElement.lang = tr.locale.split("-")[0];
    document.title = tr("My cycle");
  }, [tr]);
  const [picker, setPicker] = useState(false),
    [month, setMonth] = useState(() => new Date(2000, 0, 1));
  const year = month.getFullYear(),
    number = month.getMonth(),
    days = new Date(year, number + 1, 0).getDate();
  function choose() {
    clearCoverCookie();
    const target = consumeUnlockTarget();
    void fetch("/api/preferences", {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ camouflageEnabled: false }),
      credentials: "same-origin",
      keepalive: true,
    }).catch(() => {});
    location.replace(target);
  }
  return (
    <main id="main-content" className="period-cover">
      <header>
        <span aria-hidden="true">❀</span>
        <h1>{tr("My cycle")}</h1>
        <p>{tr("A moment to check in with your body.")}</p>
      </header>
      {!picker ? (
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
          <Button
            disabled={!ready}
            onClick={() => {
              const today = new Date();
              setMonth(new Date(today.getFullYear(), today.getMonth(), 1));
              setPicker(true);
            }}
          >
            {tr("Log period")}
          </Button>
          <small>{tr("No cycle or fertility prediction is provided.")}</small>
        </section>
      ) : (
        <section className="period-cover-card">
          <div className="calendar-controls">
            <Button
              variant="quiet"
              aria-label={tr("Previous month")}
              onClick={() => setMonth(new Date(year, number - 1, 1))}
            >
              ‹
            </Button>
            <h2>{formatMonthYear(month, language)}</h2>
            <Button
              variant="quiet"
              aria-label={tr("Next month")}
              onClick={() => setMonth(new Date(year, number + 1, 1))}
            >
              ›
            </Button>
          </div>
          <div className="period-grid">
            {[
              tr("Sun"),
              tr("Mon"),
              tr("Tue"),
              tr("Wed"),
              tr("Thu"),
              tr("Fri"),
              tr("Sat"),
            ].map((d) => (
              <span key={d}>{d}</span>
            ))}
            {Array.from({ length: month.getDay() }, (_, i) => (
              <span key={`blank${i}`} />
            ))}
            {Array.from({ length: days }, (_, i) => (
              <button
                key={i}
                onClick={choose}
                aria-label={formatFullDate(new Date(year, number, i + 1), language)}
              >
                {i + 1}
              </button>
            ))}
          </div>
          <p>{tr("Select your period start day.")}</p>
          <Button variant="quiet" onClick={() => setPicker(false)}>
            ←
          </Button>
        </section>
      )}
    </main>
  );
}
