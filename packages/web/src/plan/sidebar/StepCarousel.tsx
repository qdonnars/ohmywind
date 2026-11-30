// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { useEffect, useRef, type ReactNode } from "react";
import { useT } from "../../i18n";

/** Quiet time after the last scroll event before the page it rests on is
    read: a swipe, or a smooth scroll the page started, has settled. */
const SETTLE_MS = 120;

function reducedMotion(): boolean {
  return typeof window !== "undefined" && typeof window.matchMedia === "function"
    ? window.matchMedia("(prefers-reduced-motion: reduce)").matches
    : false;
}

export interface CarouselPage {
  /** The card's name for assistive technology: « Tout le tronçon · 5h01 ». */
  name: string;
  card: ReactNode;
}

/**
 * The cards under an open leg on a phone, side by side: the whole leg
 * first, then one card per step. A card is the panel's width less 58 px, so
 * the next one shows past the right edge; the track snaps on each. The page
 * on screen is the session's step (`page` 0 is the whole leg): a swipe that
 * settles on another card picks its step, and a step picked elsewhere (a
 * column of the table, the arrows) brings its card in.
 *
 * Under it, the arrows, the name of the page on screen (read out as it
 * changes) and a dot per card. Until the first gesture the track sways
 * once or twice to the left and a line says it can be swiped; under
 * reduced motion, the line alone.
 */
export function StepCarousel({
  pages,
  page,
  onPage,
  pageLabel,
  hint,
  onGesture,
}: {
  pages: CarouselPage[];
  page: number;
  onPage: (page: number) => void;
  /** What the line under the cards says of `page`. */
  pageLabel: string;
  hint: boolean;
  /** The reader moved through the steps: the hint goes. */
  onGesture: () => void;
}) {
  const { t } = useT();
  const pagerRef = useRef<HTMLDivElement>(null);
  const last = pages.length - 1;
  // The page as last rendered, for the scroll handler, which outlives a
  // render: a settled scroll on the page already shown asks for nothing.
  const pageRef = useRef(page);
  useEffect(() => {
    pageRef.current = page;
  });

  const pitch = (pager: HTMLElement): number => {
    const cards = pager.querySelectorAll<HTMLElement>("[data-carousel-card]");
    if (cards.length > 1) return cards[1].offsetLeft - cards[0].offsetLeft;
    return cards[0]?.offsetWidth ?? 0;
  };

  // The page moved from elsewhere: bring its card in, at once the first
  // time (a leg opened on a step), smoothly after.
  const placed = useRef(false);
  useEffect(() => {
    const pager = pagerRef.current;
    if (!pager || typeof pager.scrollTo !== "function") return;
    const step = pitch(pager);
    if (step <= 0) return;
    const target = page * step;
    const first = !placed.current;
    placed.current = true;
    if (Math.abs(pager.scrollLeft - target) < 2) return;
    pager.scrollTo({ left: target, behavior: first || reducedMotion() ? "auto" : "smooth" });
  }, [page]);

  const settle = useRef<ReturnType<typeof setTimeout> | null>(null);
  useEffect(() => () => {
    if (settle.current !== null) clearTimeout(settle.current);
  }, []);
  const onScroll = () => {
    if (settle.current !== null) clearTimeout(settle.current);
    settle.current = setTimeout(() => {
      settle.current = null;
      const pager = pagerRef.current;
      if (!pager) return;
      const step = pitch(pager);
      if (step <= 0) return;
      const at = Math.max(0, Math.min(last, Math.round(pager.scrollLeft / step)));
      if (at !== pageRef.current) onPage(at);
    }, SETTLE_MS);
  };

  const go = (to: number) => {
    onGesture();
    onPage(Math.max(0, Math.min(last, to)));
  };

  return (
    <div>
      <div
        ref={pagerRef}
        onScroll={onScroll}
        onPointerDown={onGesture}
        onWheel={onGesture}
        role="region"
        aria-roledescription={t("plan.steps.carousel")}
        aria-label={t("plan.steps.carouselLabel")}
        className="ow-noscroll @container relative -mx-4 overflow-x-auto pt-2.5 pb-1"
        style={{ scrollSnapType: "x mandatory", scrollPaddingLeft: 16 }}
      >
        <div
          className={`flex gap-2.5 px-4 w-max ${hint ? "ow-nudge" : ""}`}
        >
          {pages.map((p, i) => (
            <article
              key={i}
              data-carousel-card=""
              aria-label={p.name}
              className="shrink-0"
              style={{ width: "calc(100cqw - 58px)", scrollSnapAlign: "start" }}
            >
              {p.card}
            </article>
          ))}
          <span aria-hidden="true" className="shrink-0 w-12" />
        </div>
      </div>

      <div className="flex items-center -mx-3 pb-1">
        <button
          type="button"
          aria-label={t("plan.steps.prev")}
          title={t("plan.steps.prev")}
          disabled={page === 0}
          onClick={() => go(page - 1)}
          className="shrink-0 w-11 h-11 flex items-center justify-center"
          style={{ color: page === 0 ? "var(--ow-fg-3)" : "var(--ow-accent)" }}
        >
          <svg width="10" height="15" viewBox="0 0 8 13" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M6.5 1.5 1.5 6.5l5 5" />
          </svg>
        </button>
        <div className="flex-1 min-w-0 text-center">
          <div aria-live="polite" className="text-[12.5px] font-semibold truncate" style={{ color: "var(--ow-fg-0)" }}>
            {pageLabel}
          </div>
          <div aria-hidden="true" className="flex flex-wrap justify-center items-center gap-[5px] mt-1.5">
            {pages.map((_, i) => (
              <span
                key={i}
                className="h-1.5 rounded-[3px] transition-[width,background-color] duration-200 motion-reduce:transition-none"
                style={{
                  width: i === page ? 18 : 6,
                  background: i === page ? "var(--ow-accent)" : "var(--ow-fg-3)",
                }}
              />
            ))}
          </div>
        </div>
        <button
          type="button"
          aria-label={t("plan.steps.next")}
          title={t("plan.steps.next")}
          disabled={page === last}
          onClick={() => go(page + 1)}
          className="shrink-0 w-11 h-11 flex items-center justify-center"
          style={{ color: page === last ? "var(--ow-fg-3)" : "var(--ow-accent)" }}
        >
          <svg width="10" height="15" viewBox="0 0 8 13" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M1.5 1.5 6.5 6.5 1.5 11.5" />
          </svg>
        </button>
      </div>

      {hint && (
        <div className="flex items-center justify-center gap-2 pt-1 pb-1 text-xs text-center" style={{ color: "var(--ow-fg-1)" }}>
          <svg width="22" height="16" viewBox="0 0 26 18" fill="none" stroke="var(--ow-accent)" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" className="ow-hint-arrow shrink-0">
            <path d="M24 9H8M13 4 8 9l5 5" />
            <path d="M3 4v10" opacity=".5" />
          </svg>
          {t("plan.steps.swipeHint")}
        </div>
      )}
    </div>
  );
}
