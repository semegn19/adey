import { Suspense } from "react";
import { cookies } from "next/headers";
import { languageOf } from "@/lib/i18n";
import { PeriodCover } from "@/components/features/period-cover";
export const metadata = {
  title: { absolute: "My cycle" },
  description: "A simple period calendar.",
  icons: { icon: "/calendar-symbol.svg" },
  robots: { index: false, follow: false },
};
async function Calendar() {
  const jar = await cookies();
  return <PeriodCover language={languageOf(jar.get("adey_language")?.value)} />;
}
export default function CalendarPage() {
  return (
    <Suspense fallback={<div className="neutral-cover" />}>
      <Calendar />
    </Suspense>
  );
}
