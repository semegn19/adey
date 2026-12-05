"use client";
import { useLanguage, useUiTranslation } from "@/context/LocaleContext";
import { localeTag } from "@/lib/i18n";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  useState,
  useRef,
  useCallback,
  useEffect,
  type FormEvent,
  type ReactNode,
} from "react";
import { Button } from "@/components/ui/button";
import { Alert } from "@/components/ui/alert";
import { PageGuideButton } from "@/components/protected/page-guide";
import { useFeatures, featureError } from "./feature-provider";
import type { FeatureCommand } from "@/types/features";
export const route = (page: string, id?: string) =>
  `/dashboard${page === "home" ? "" : "/" + page}${id ? "/" + encodeURIComponent(id) : ""}`;
export function Go({
  page,
  id,
  children,
  className = "",
  overlay = false,
  variant = "secondary",
}: {
  page: string;
  id?: string;
  children: ReactNode;
  className?: string;
  overlay?: boolean;
  variant?: "primary" | "secondary" | "quiet" | "link";
}) {
  const isLink = overlay || variant === "link";
  const classes = isLink
    ? `feature-link ${overlay ? "card-stretched-link " : ""}${className}`.trim()
    : `button button-${variant} ${className}`.trim();
  return (
    <Link className={classes} href={route(page, id)}>
      {children}
      {isLink && <span aria-hidden="true">↗</span>}
    </Link>
  );
}
export function Title({
  title,
  description,
  children,
}: {
  title: string;
  description?: string;
  children?: ReactNode;
}) {
  const pathname = usePathname();
  const page = pathname.split("/")[2] || "home";
  return (
    <header className="feature-title">
      <div>
        <div className="feature-title-row">
          <h1>{title}</h1>
          <PageGuideButton key={page} page={page} />
        </div>
        {description && <p>{description}</p>}
      </div>
      {children}
    </header>
  );
}
export function Notice({ children }: { children: ReactNode }) {
  return <p className="demo-note">{children}</p>;
}
export function Empty({ children }: { children: ReactNode }) {
  return <div className="feature-empty">{children}</div>;
}
export function Tabs({
  items,
  active,
}: {
  items: [string, string][];
  active: string;
}) {
  const tr = useUiTranslation();
  return (
    <nav className="feature-tabs" aria-label={tr("Section navigation")}>
      {items.map(([page, label]) => (
        <Link
          key={page}
          href={route(page)}
          aria-current={active === page ? "page" : undefined}
        >
          {label}
        </Link>
      ))}
    </nav>
  );
}
export function Act({
  command,
  children,
  variant = "secondary",
  disabled = false,
}: {
  command: FeatureCommand;
  children: ReactNode;
  variant?: "primary" | "secondary" | "quiet";
  disabled?: boolean;
}) {
  const { act, busy } = useFeatures();
  return (
    <Button
      variant={variant}
      disabled={busy || disabled}
      onClick={() => void act(command)}
    >
      {children}
    </Button>
  );
}
export function FeatureForm({
  children,
  submit,
  label = "Save",
  reset = true,
}: {
  children: ReactNode;
  submit: (form: FormData) => FeatureCommand;
  label?: string;
  reset?: boolean;
}) {
  const tr = useUiTranslation();
  const { act, busy } = useFeatures();
  const [error, setError] = useState<string | null>(null);
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    setError(null);
    try {
      const command = submit(new FormData(form));
      if ((await act(command)) && reset) form.reset();
    } catch {
      setError(tr("Check your details and try again."));
    }
  }
  return (
    <form className="feature-form" onSubmit={save}>
      <fieldset disabled={busy}>
        {children}
        {error && <Alert>{tr(error)}</Alert>}
        <Button type="submit" loading={busy}>
          {tr(label)}
        </Button>
      </fieldset>
    </form>
  );
}
export function Field({
  name,
  label,
  type = "text",
  required = false,
  value,
  maxLength = 2000,
}: {
  name: string;
  label: string;
  type?: string;
  required?: boolean;
  value?: string;
  maxLength?: number;
}) {
  return (
    <label className="field">
      {label}
      {type === "textarea" ? (
        <textarea
          className="input"
          name={name}
          defaultValue={value}
          required={required}
          maxLength={maxLength}
          rows={4}
        />
      ) : (
        <input
          className="input"
          name={name}
          type={type}
          defaultValue={value}
          required={required}
          maxLength={maxLength}
        />
      )}
    </label>
  );
}
export const value = (form: FormData, key: string) =>
  String(form.get(key) ?? "").trim();
export function useTask() {
  const [busy, setBusy] = useState(false),
    [error, setError] = useState<string | null>(null);
  const working = useRef(false);
  const run = useCallback(
    async <T,>(task: () => Promise<T>): Promise<T | undefined> => {
      if (working.current) return;
      working.current = true;
      setBusy(true);
      setError(null);
      try {
        return await task();
      } catch (e) {
        setError(featureError(e));
        return undefined;
      } finally {
        working.current = false;
        setBusy(false);
      }
    },
    [],
  );
  return { busy, error, run };
}
export function useNow() {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 5000);
    return () => clearInterval(timer);
  }, []);
  return now;
}
export function download(
  content: string,
  name: string,
  type = "application/json",
) {
  const url = URL.createObjectURL(new Blob([content], { type }));
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function ListenButton({
  text,
  variant = "quiet",
}: {
  text: string;
  variant?: "primary" | "secondary" | "quiet";
}) {
  const tr = useUiTranslation();
  const language = useLanguage();
  const [speaking, setSpeaking] = useState(false);
  const [supported, setSupported] = useState(false);

  useEffect(() => {
    queueMicrotask(() => {
      setSupported(typeof window !== "undefined" && "speechSynthesis" in window);
    });
  }, []);

  useEffect(() => {
    return () => {
      if (speaking && typeof window !== "undefined" && "speechSynthesis" in window) {
        window.speechSynthesis.cancel();
      }
    };
  }, [speaking]);

  function toggleSpeech() {
    if (typeof window === "undefined" || !("speechSynthesis" in window)) {
      return;
    }
    const synth = window.speechSynthesis;
    if (speaking) {
      synth.cancel();
      setSpeaking(false);
      return;
    }
    synth.cancel();
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = localeTag[language];
    utterance.onend = () => setSpeaking(false);
    utterance.onerror = () => setSpeaking(false);
    setSpeaking(true);
    synth.speak(utterance);
  }

  if (!supported || !text.trim()) return null;

  return (
    <Button
      type="button"
      variant={variant}
      aria-pressed={speaking}
      onClick={toggleSpeech}
    >
      {speaking ? tr("Stop audio") : tr("Listen")}
    </Button>
  );
}
