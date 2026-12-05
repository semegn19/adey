"use client";

import { useSyncExternalStore } from "react";
import { usePathname } from "next/navigation";
import { usePreferredLanguage } from "@/context/LocaleContext";
import { backendReadiness } from "@/lib/backend-readiness";
import { translate } from "@/lib/i18n";
import { Button } from "./ui/button";
import { Spinner } from "./ui/spinner";

export function BackendWakeupNotice() {
  const state = useSyncExternalStore(backendReadiness.subscribe, backendReadiness.getSnapshot, () => "idle");
  const language = usePreferredLanguage();
  const pathname = usePathname();
  const tr = (text: string) => translate(text, language);
  // The neutral cover screen and quick-exit controls must remain unobstructed.
  if (pathname === "/calendar" || (state !== "waking" && state !== "unavailable")) return null;
  const unavailable = state === "unavailable";

  return (
    <aside className="backend-wakeup-notice" aria-labelledby="backend-wakeup-title">
      <div role="status" aria-live="polite" aria-atomic="true">
        <h2 id="backend-wakeup-title">
          {!unavailable && <Spinner />}
          {unavailable ? tr("Connection delayed") : tr("Getting Adey ready")}
        </h2>
        <p>{unavailable
          ? tr("We couldn’t reach the server yet. Check your connection, then try again.")
          : tr("The server may be waking up. This can take about a minute. Please keep this page open; we’ll continue automatically.")}</p>
      </div>
      {unavailable && <Button variant="secondary" onClick={() => { void backendReadiness.ensure().catch(() => {}); }}>{tr("Try again")}</Button>}
    </aside>
  );
}
