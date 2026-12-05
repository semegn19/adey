import { cookies } from "next/headers";
import { Suspense, type ReactNode } from "react";
import { Skeleton } from "@/components/ui/skeleton";
import { LocaleProvider } from "@/context/LocaleContext";
import { languageOf } from "@/lib/i18n";

async function AuthLocaleGate({ children }: { children: ReactNode }) {
  const cookieStore = await cookies();
  const lang = languageOf(cookieStore.get("adey_language")?.value);
  return <LocaleProvider language={lang}>{children}</LocaleProvider>;
}

export default function AuthGroupLayout({ children }: { children: ReactNode }) {
  return (
    <Suspense fallback={<Skeleton />}>
      <AuthLocaleGate>{children}</AuthLocaleGate>
    </Suspense>
  );
}
