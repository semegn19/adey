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
  languageOf,
  uiLabel,
  demoText,
  localeTag,
  hasKnownLabel,
  type Language,
} from "@/lib/i18n";
const LocaleContext = createContext<Language>("en");
export function LocaleProvider({
  language,
  children,
}: {
  language: Language;
  children: ReactNode;
}) {
  useEffect(() => {
    document.documentElement.lang = language;
  }, [language]);
  return (
    <LocaleContext.Provider value={language}>{children}</LocaleContext.Provider>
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

function subscribePreference(listener: () => void) {
  window.addEventListener("adey:language", listener);
  return () => window.removeEventListener("adey:language", listener);
}
export function usePreferredLanguage() {
  return useSyncExternalStore(subscribePreference,
    () => languageOf(document.cookie.split("; ").find(c => c.startsWith("adey_language="))?.split("=")[1]),
    () => "en" as Language);
}
