"use client";
import Link from "next/link";
import type { ReactNode } from "react";
import { useUiTranslation } from "@/context/LocaleContext";
import { Brand, Bloom } from "../brand";
import { Icon } from "../ui/icon";
export function AuthShell({ children }: { children: ReactNode }) {
  const tr = useUiTranslation();
  return (
    <div className="auth-page">
      <header className="site-header">
        <Brand label={tr("Adey home")} />
        <Link className="text-link" href="/">
          <Icon name="back" /> {tr("Home")}
        </Link>
      </header>
      <main id="main-content" className="auth-layout">
        <aside className="auth-story" aria-label={tr("About Adey")}>
          <span className="eyebrow">{tr("A little care. A little connection.")}</span>
          <h2>
            {tr("You deserve room to bloom.")}
          </h2>
          <p>
            {tr(
              "A community built around women’s everyday lives. For the questions, the conversations, and the moments you need support.",
            )}
          </p>
          <div className="auth-flowers">
            <Bloom />
            <Bloom className="bloom-pink" />
          </div>
          <span className="story-note">{tr("Rooted in Ethiopia. Growing together.")}</span>
        </aside>
        <section className="auth-panel">{children}</section>
      </main>
      <footer className="auth-footer">{tr("Your pace. Your choices. Your space.")}</footer>
    </div>
  );
}
