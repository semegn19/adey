import { Suspense } from "react";
import { cookies } from "next/headers";
import { previewEnabled } from "@/lib/preview";
import { languageOf } from "@/lib/i18n";
import { PublicLanding } from "@/components/public-landing";
import { Skeleton } from "@/components/ui/skeleton";

async function LandingContent() {
  const jar = await cookies();
  const initialLanguage = languageOf(jar.get("adey_language")?.value);
  return <PublicLanding initialLanguage={initialLanguage} showPreview={previewEnabled()} />;
}

export default function HomePage() {
  return (
    <Suspense fallback={<Skeleton />}>
      <LandingContent />
    </Suspense>
  );
}
