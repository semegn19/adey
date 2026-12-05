"use client";

import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import Link from "next/link";
import { useUiTranslation } from "@/context/LocaleContext";
import { Button } from "@/components/ui/button";
import { getPageGuide } from "@/lib/page-guides";

export function PageGuideButton({ page }: { page: string }) {
  const tr = useUiTranslation();
  const [open, setOpen] = useState(false);
  const guide = getPageGuide(page);

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open]);

  const modal =
    open && typeof document !== "undefined"
      ? createPortal(
          <div
            className="page-guide-backdrop"
            onClick={() => setOpen(false)}
          >
            <div
              className="page-guide-modal card"
              role="dialog"
              aria-modal="true"
              aria-labelledby="page-guide-title"
              onClick={(e) => e.stopPropagation()}
            >
              <span className="eyebrow">{tr("Page guide")}</span>
              <h2 id="page-guide-title">{tr(guide.title)}</h2>
              <p className="page-guide-summary">{tr(guide.summary)}</p>
              <h3 className="page-guide-subheading">{tr("How to use this page")}</h3>
              <ol className="page-guide-steps">
                {guide.steps.map((step, idx) => (
                  <li key={idx}>{tr(step)}</li>
                ))}
              </ol>
              <div className="action-row">
                <Button variant="primary" onClick={() => setOpen(false)}>
                  {tr("Got it")}
                </Button>
                {page !== "ask" && (
                  <Link
                    href="/dashboard/ask"
                    className="button button-secondary"
                    onClick={() => setOpen(false)}
                  >
                    {tr("Ask Adey")}
                  </Link>
                )}
              </div>
            </div>
          </div>,
          document.body,
        )
      : null;

  return (
    <>
      <button
        type="button"
        className="page-title-help-btn"
        aria-label={tr("How this page works")}
        title={tr("How this page works")}
        aria-haspopup="dialog"
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
      >
        <span aria-hidden="true">?</span>
      </button>
      {modal}
    </>
  );
}
