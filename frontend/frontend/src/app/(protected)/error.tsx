"use client";
import { translate } from "@/lib/i18n";
import { usePreferredLanguage } from "@/context/LocaleContext";
import { Button } from "@/components/ui/button";
import { Alert } from "@/components/ui/alert";
export default function ProtectedError({ reset }: { reset: () => void }) {
  const language=usePreferredLanguage();
  return (
    <main id="main-content" className="account-page">
      <Alert>
        {translate("Your workspace could not load. No changes have been confirmed.",language)}
      </Alert>
      <Button onClick={reset}>{translate("Try again",language)}</Button>
      <a className="feature-link" href="/calendar">
        {translate("Open period tracker",language)}
      </a>
    </main>
  );
}
