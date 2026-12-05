"use client";
import {usePreferredLanguage} from "@/context/LocaleContext";
import {translate} from "@/lib/i18n";
export function SkipLink() {
  const language=usePreferredLanguage();
  return <a href="#main-content" className="skip-link">{translate("Skip to content",language)}</a>;
}
