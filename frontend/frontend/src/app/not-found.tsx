import { Suspense } from "react";
import { cookies } from "next/headers";
import type { Metadata } from "next";
import { Brand, Bloom } from "@/components/brand";
import { ButtonLink } from "@/components/ui/button";
import { Icon } from "@/components/ui/icon";
import { Skeleton } from "@/components/ui/skeleton";
import { languageOf, translate } from "@/lib/i18n";

export const metadata: Metadata = { title: "Page not found" };

async function NotFoundContent() {
  const jar = await cookies();
  const lang = languageOf(jar.get("adey_language")?.value);
  return (
    <>
      <header className="site-header">
        <Brand label={translate("Adey home", lang)} />
      </header>
      <main id="main-content" className="not-found">
        <Bloom />
        <span className="eyebrow">{translate("404 · A little off the path", lang)}</span>
        <h1>{translate("Let’s find your way back.", lang)}</h1>
        <p>{translate("That page may have moved, or the link might be incomplete.", lang)}</p>
        <ButtonLink href="/">
          {translate("Back to Adey", lang)} <Icon name="arrow" />
        </ButtonLink>
      </main>
    </>
  );
}

export default function NotFound() {
  return (
    <Suspense fallback={<Skeleton />}>
      <NotFoundContent />
    </Suspense>
  );
}
