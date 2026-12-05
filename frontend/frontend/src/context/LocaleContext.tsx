"use client";
import {
  createContext,
  useContext,
  useEffect,
  useMemo,
  useSyncExternalStore,
  type ReactNode,
} from "react";
import {
  translate,
  uiLabel,
  demoText,
  localeTag,
  hasKnownLabel,
  type Language,
} from "@/lib/i18n";
import { readLanguagePreference, subscribeLanguagePreference } from "@/lib/language-preference";
const LocaleContext = createContext<Language>("en");
export function LocaleProvider({
  language,
  children,
}: {
  language: Language;
  children: ReactNode;
}) {
  const preferredLanguage = usePreferredLanguage(language);
  useEffect(() => {
    document.documentElement.lang = preferredLanguage;
  }, [preferredLanguage]);
  return (
    <LocaleContext.Provider value={preferredLanguage}>{children}</LocaleContext.Provider>
  );
}
export const useLanguage = () => useContext(LocaleContext);
export function useUiTranslation() {
  const language = useLanguage();
  return useMemo(
    () =>
      Object.assign((text: string) => translate(text, language), {
        locale: localeTag[language],
        label: (value: string) => uiLabel(value, language),
        demo: (text: string) => demoText(text, language),
        apiError: (err: unknown, fallback: string) => {
          if (err && typeof err === "object" && "code" in err) {
            const code = String((err as { code: unknown }).code ?? "");
            const serverMsg =
              "serverMessage" in err &&
              typeof (err as { serverMessage?: unknown }).serverMessage === "string"
                ? (err as { serverMessage: string }).serverMessage
                : undefined;
            if (hasKnownLabel(code)) return uiLabel(code, language);
            if (serverMsg) return translate(serverMsg, language);
            return uiLabel(code, language);
          }
          return translate(fallback, language);
        },
      }),
    [language],
  );
}

export function usePreferredLanguage(fallback: Language = "en") {
  return useSyncExternalStore(subscribeLanguagePreference,
    () => readLanguagePreference() ?? fallback,
    () => fallback);
}
