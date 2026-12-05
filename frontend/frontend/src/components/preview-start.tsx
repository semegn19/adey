"use client";
import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import { usePreferredLanguage } from "@/context/LocaleContext";
import { translate } from "@/lib/i18n";
import { apiClient } from "@/lib/api-client";
import { Button } from "@/components/ui/button";
import { Alert } from "@/components/ui/alert";
import { Skeleton } from "@/components/ui/skeleton";
export function PreviewStart() {
  const params = useSearchParams();
  const language = usePreferredLanguage();
  const [error, setError] = useState(false);
  const pending = useRef(false);
  async function start() {
    if (pending.current) return;
    pending.current = true;
    setError(false);
    try {
      await apiClient.auth.startPreview();
      const next = params.get("next") || "/dashboard";
      location.replace(
        /^\/dashboard(?:\/[^?#\\]*)?$/.test(next) ? next : "/dashboard",
      );
    } catch {
      setError(true);
      pending.current = false;
    }
  }
  const launch = useRef(start);
  useEffect(() => {
    void launch.current();
  }, []);
  return (
    <main className="page-width">
      <h1>{translate("Opening your UI preview", language)}</h1>
      <p>{translate("No sign-in needed. Use fictional details to explore the demo.", language)}</p>
      {error ? (
        <Alert>
          {translate("Preview could not start.", language)}{" "}
          <Button onClick={() => void start()}>{translate("Try again", language)}</Button>
        </Alert>
      ) : (
        <Skeleton label={translate("Loading your space…", language)} />
      )}
    </main>
  );
}
