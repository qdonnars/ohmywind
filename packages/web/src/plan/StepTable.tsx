// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

/**
 * The steps of an open leg side by side, one column each.
 *
 * The « detail » of a leg used to be one step at a time, reached with the
 * arrows of the card: to see when the wind filled in, the reader walked
 * five cards and remembered four. Here the five are one table, read like
 * the forecast tables of the explore page (the hour with the wind's arrow,
 * wind over gust on its Beaufort tint, sea on its own ramp, current
 * over the strongest met when a race lies off the middle of the step, speed).
 * It is what an open leg shows first, the whole of it ringed, beside or over
 * the card of the average; a tap on a column opens that step in the card, a
 * second tap or « ‹ Tout » in the corner returns to the whole leg.
 *
 * The units are in the row labels, once. A row that has nothing to say on
 * any step is not drawn: the sea without sea data, the current when no step
 * carries one worth reporting (same rule as the card).
 */

import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import type { AggregatedLeg } from "./aggregateLegs";
import { buildLegSummaryCells, currentPeakOf } from "./aggregateLegs";
import { CellAlert } from "../components/AlertChip";
import { DirectionArrow } from "../components/DirectionArrow";
import {
  CURRENT_RELEVANCE_THRESHOLD_KN,
  beaufortLevel,
  waveInk,
  waveLevel,
  windSoftVar,
  windTextVar,
} from "../domain/thresholds";
import { fmtClock } from "../domain/datetime";
import { ChevronIcon } from "./compare/icons";
import { COL_PX, LABEL_MIN_PX } from "./stepTableLayout";
import { num1 } from "./format";
import { useT } from "../i18n";


const ACCENT = "var(--ow-accent)";

/** The scroller runs 16 px past the panel on each side (`-mx-4 px-4`), so
    the table reaches the screen's edge. Chrome holds a sticky cell at the
    scroller's edge, Safari at the start of its padding, 16 px in: there the
    figures scrolling past showed in the strip left of the labels. A solid
    shadow as wide as the padding covers that strip wherever the label is
    held; where it lands outside the scroller, the scroller clips it. It
    also reaches 5 px up, over the gap between two rows, where the alert
    marker of a cell (5 px above its fill) would show past the labels. */
const LABEL_STICKY_STYLE = {
  background: "var(--ow-bg-2)",
  boxShadow: "-16px 0 0 var(--ow-bg-2), 0 -5px 0 var(--ow-bg-2), -16px -5px 0 var(--ow-bg-2)",
} as const;

/** The ends of a row of fills are rounded, the cells between are flush. */
function endRadius(i: number, n: number): string {
  if (n === 1) return "7px";
  if (i === 0) return "7px 0 0 7px";
  if (i === n - 1) return "0 7px 7px 0";
  return "0";
}

/** The picked column is ringed in accent over its two fills: the sides, the
    top of the wind and the bottom of the sea. */
function ring(edge: "top" | "bottom"): string {
  const cap = edge === "top" ? "inset 0 2px 0" : "inset 0 -2px 0";
  return `inset 2px 0 0 ${ACCENT}, inset -2px 0 0 ${ACCENT}, ${cap} ${ACCENT}`;
}

/** With no step picked the card below reads the whole leg, and so does the
    ring: each fill is outlined from end to end. */
function ringRow(i: number, n: number): string {
  const edges = [`inset 0 2px 0 ${ACCENT}`, `inset 0 -2px 0 ${ACCENT}`];
  if (i === 0) edges.push(`inset 2px 0 0 ${ACCENT}`);
  if (i === n - 1) edges.push(`inset -2px 0 0 ${ACCENT}`);
  return edges.join(", ");
}

function Unit({ children }: { children: string }) {
  return (
    <span className="font-medium" style={{ color: "var(--ow-fg-2)" }}>
      {children}
    </span>
  );
}

/** A row's label, in the column that stays put when the table scrolls. It
    takes the background of the open leg it sits in, or the figures would
    show through it. */
function RowLabel({
  strong = false,
  unit,
  children,
  className = "",
}: {
  strong?: boolean;
  unit?: string;
  children?: string;
  className?: string;
}) {
  return (
    <div
      role="rowheader"
      className={`sticky left-0 z-[2] self-stretch flex items-center pr-2 whitespace-nowrap ${
        strong ? "text-[11.5px] font-semibold" : "text-[10.5px]"
      } ${className}`}
      style={{ ...LABEL_STICKY_STYLE, color: strong ? "var(--ow-fg-0)" : "var(--ow-fg-1)" }}
    >
      {/* One inline run: as two flex items, the space between the label
          and its unit would be dropped. */}
      <span>
        {children}
        {unit && <>{" "}<Unit>{unit}</Unit></>}
      </span>
    </div>
  );
}

/** The edge fade and the « › » of a table wider than the panel. */
const FADE_PX = 56;
/** What « › » scrolls by: three columns. */
const MORE_PX = 3 * COL_PX;

function prefersReducedMotion(): boolean {
  return typeof window !== "undefined" && typeof window.matchMedia === "function"
    ? window.matchMedia("(prefers-reduced-motion: reduce)").matches
    : false;
}

export function StepTable({
  steps,
  selected,
  onSelect,
  phone = false,
  onScrolled,
}: {
  steps: AggregatedLeg[];
  /** Index of the step open in the card below, null for the whole leg. */
  selected: number | null;
  onSelect: (index: number | null) => void;
  /** Below lg, the table sits over the carousel of the cards
      (`LegExpanded`): a pointer under the columns links the table to the
      card on screen, and a table wider than the panel fades out on its
      right edge with a « › » that scrolls it by three columns. */
  phone?: boolean;
  /** Called when the reader scrolls the table: a first gesture, for the
      hint of the carousel. */
  onScrolled?: () => void;
}) {
  const { t } = useT();
  const n = steps.length;
  // Only the alerts no figure says by its colour (a chop, a wind against
  // the current): the height of the sea is the tint of its cell already.
  const flags = steps.map((s) => buildLegSummaryCells(s).alert);
  const hasSea = steps.some((s) => s.hs_avg_m != null);
  const hasCurrent = steps.some(
    (s) => (s.current_max_kn ?? 0) >= CURRENT_RELEVANCE_THRESHOLD_KN || s.current_unknown,
  );
  const hasPeak = steps.some((s) => currentPeakOf(s) != null);

  // The arrows and the cards move the selection too: past the fifth step
  // the picked column may be off screen, so the table brings it back,
  // sideways only and clear of the sticky labels (and of the fade on a
  // phone). Scrolling the table itself never changes the step. By hand
  // rather than `scrollIntoView`, which also scrolled the panel up or down.
  const scrollerRef = useRef<HTMLDivElement>(null);
  const pickedRef = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    const scroller = scrollerRef.current;
    const col = pickedRef.current;
    if (!scroller || !col || typeof scroller.scrollTo !== "function") return;
    const labelPx = scroller.querySelector<HTMLElement>('[role="rowheader"]')?.offsetWidth ?? LABEL_MIN_PX;
    const left = col.getBoundingClientRect().left - scroller.getBoundingClientRect().left + scroller.scrollLeft;
    const right = left + col.offsetWidth;
    const reserved = phone ? FADE_PX : 16;
    let target: number | null = null;
    if (left < scroller.scrollLeft + labelPx) target = left - labelPx;
    else if (right > scroller.scrollLeft + scroller.clientWidth - reserved) {
      target = right - scroller.clientWidth + reserved;
    }
    if (target === null) return;
    scroller.scrollTo({ left: Math.max(0, target), behavior: prefersReducedMotion() ? "auto" : "smooth" });
  }, [selected, phone]);

  // A table wider than the panel, not scrolled to its end: the fade and the
  // « › » say there is more to the right. Measured, the panel's width moves.
  const [more, setMore] = useState(false);
  const measure = useCallback(() => {
    const scroller = scrollerRef.current;
    if (!scroller) return;
    setMore(scroller.scrollLeft + scroller.clientWidth < scroller.scrollWidth - 8);
  }, []);
  useLayoutEffect(() => {
    if (!phone) return;
    measure();
    const scroller = scrollerRef.current;
    if (!scroller || typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(measure);
    ro.observe(scroller);
    return () => ro.disconnect();
  }, [phone, n, measure]);

  // A tap on the picked step lets go of it: back to the whole leg.
  const pick = (i: number) => () => onSelect(i === selected ? null : i);
  const fillRing = (i: number, edge: "top" | "bottom"): string =>
    selected == null ? ringRow(i, n) : i === selected ? ring(edge) : "none";

  return (
    <div className="relative -mx-4">
    {/* `contain: inline-size`: the table sits in a cell of the legs table,
        which grows to its widest content. Ten steps would have widened the
        whole panel (#385); contained, they scroll inside it instead. */}
    <div
      ref={scrollerRef}
      onScroll={() => {
        if (phone) measure();
        onScrolled?.();
      }}
      className="relative overflow-x-auto px-4"
      style={{ contain: "inline-size", scrollbarWidth: phone ? "none" : "thin" }}
    >
      <div
        role="table"
        aria-label={t("plan.steps.table.label")}
        className="grid items-center w-max tabular-nums"
        style={{ gridTemplateColumns: `minmax(${LABEL_MIN_PX}px, max-content) repeat(${n}, ${COL_PX}px)` }}
      >
        {/* Start time of each step, with the arrow of its wind: the control
            that picks it. 28 px high; its hit area runs down over the top
            of the wind, so the finger gets 44 px without a taller line. */}
        <div role="row" className="contents">
          {selected != null && !phone ? (
            // The way back from a step, in the corner the labels leave free:
            // a second tap on the column does it too, but nothing says so.
            // Not on a phone: the first card of the carousel and its « ‹ »
            // arrow are that way back.
            <div className="sticky left-0 z-[2] self-stretch flex items-center" style={LABEL_STICKY_STYLE}>
              <button
                type="button"
                onClick={() => onSelect(null)}
                aria-label={t("plan.steps.wholeLeg")}
                className="-ml-1 pl-1 pr-2 min-h-[32px] inline-flex items-center gap-0.5 text-[11.5px] font-semibold whitespace-nowrap"
                style={{ color: ACCENT }}
              >
                <ChevronIcon direction="left" size={10} />
                {t("plan.steps.all")}
              </button>
            </div>
          ) : (
            <RowLabel />
          )}
          {steps.map((s, i) => {
            const active = i === selected;
            return (
              <div key={i} role="columnheader" className="flex">
                <button
                  ref={active ? pickedRef : undefined}
                  type="button"
                  aria-pressed={active}
                  aria-label={`${t("plan.steps.stepLabel", {
                    index: i + 1,
                    total: n,
                    time: fmtClock(s.start_time),
                  })}, ${Math.round(s.twd_avg_deg)}°`}
                  onClick={pick(i)}
                  className="relative z-[1] w-full inline-flex items-center justify-center gap-1 text-[11.5px] after:absolute after:inset-x-0 after:top-0 after:-bottom-4 after:content-['']"
                  style={{
                    height: 28,
                    fontWeight: active || selected == null ? 700 : 600,
                    // Whole leg: every hour reads at full strength, on one
                    // quiet line. A step picked: it alone, in accent.
                    color: active ? ACCENT : selected == null ? "var(--ow-fg-0)" : "var(--ow-fg-2)",
                    borderBottom: `2px solid ${
                      active ? ACCENT : selected == null ? "var(--ow-accent-line)" : "transparent"
                    }`,
                  }}
                >
                  {fmtClock(s.start_time)}
                  <span style={{ color: active ? ACCENT : "var(--ow-fg-2)" }}>
                    <DirectionArrow deg={s.twd_avg_deg} from size={10} />
                  </span>
                </button>
              </div>
            );
          })}
        </div>

        <div role="row" className="contents">
          <RowLabel strong unit="kn">{t("panel.legDetail.rowWind")}</RowLabel>
          {steps.map((s, i) => {
            const level = beaufortLevel(s.tws_avg_kn);
            return (
              <div
                key={i}
                role="cell"
                onClick={pick(i)}
                className="relative flex flex-col items-center justify-center gap-0.5 leading-none cursor-pointer"
                style={{
                  height: 40,
                  background: windSoftVar(level),
                  color: windTextVar(level),
                  borderRadius: endRadius(i, n),
                  boxShadow: fillRing(i, "top"),
                }}
              >
                <span className="text-[15px] font-bold">{Math.round(s.tws_avg_kn)}</span>
                {s.gust_max_kn != null && (
                  <span className="text-[10px] font-semibold opacity-70">
                    ↑{Math.round(s.gust_max_kn)}
                  </span>
                )}
                {!hasSea && flags[i] && <CellAlert label={flags[i]} />}
              </div>
            );
          })}
        </div>

        {hasSea && (
          <div role="row" className="contents">
            <RowLabel strong unit="m" className="mt-[3px]">{t("panel.legDetail.rowSea")}</RowLabel>
            {steps.map((s, i) => {
              const hs = s.hs_avg_m;
              return (
                <div
                  key={i}
                  role="cell"
                  onClick={pick(i)}
                  className="relative mt-[3px] flex items-center justify-center text-[13.5px] font-bold cursor-pointer"
                  style={{
                    height: 30,
                    background: hs != null ? `var(--ow-wave-${waveLevel(hs)})` : "var(--ow-bg-1)",
                    color: hs == null ? "var(--ow-fg-2)" : waveInk(hs),
                    borderRadius: endRadius(i, n),
                    boxShadow: fillRing(i, "bottom"),
                  }}
                >
                  {hs != null ? num1(hs) : "—"}
                  {flags[i] && <CellAlert label={flags[i]} />}
                </div>
              );
            })}
          </div>
        )}

        {hasCurrent && (
          <div role="row" className="contents">
            <RowLabel unit="kn" className="mt-1">{t("panel.legDetail.rowCurrent")}</RowLabel>
            {steps.map((s, i) => {
              const speed = s.current_speed_kn;
              const peak = currentPeakOf(s);
              const shown = speed != null && (s.current_max_kn ?? 0) >= CURRENT_RELEVANCE_THRESHOLD_KN;
              return (
                <div
                  key={i}
                  role="cell"
                  className="mt-1 flex flex-col items-center justify-center gap-0.5 leading-none text-[11.5px] font-semibold"
                  style={{ height: hasPeak ? 32 : 24, color: shown ? "var(--ow-current)" : "var(--ow-fg-3)" }}
                  title={speed == null && s.current_unknown ? t("panel.legDetail.currentUnknown") : undefined}
                >
                  <span className="flex items-center gap-[3px]">
                    {shown && s.current_direction_to_deg != null && (
                      <DirectionArrow deg={s.current_direction_to_deg} from={false} size={10} />
                    )}
                    {speed != null ? num1(speed) : s.current_unknown ? "?" : "·"}
                  </span>
                  {/* The strongest met on the step, written like a gust. */}
                  {peak != null && <span className="text-[10px] opacity-80">↑{num1(peak)}</span>}
                </div>
              );
            })}
          </div>
        )}

        <div role="row" className="contents">
          <RowLabel unit="kn" className="mt-0.5 border-t border-[var(--ow-line)]">
            {t("panel.legDetail.rowSpeed")}
          </RowLabel>
          {steps.map((s, i) => (
            <div
              key={i}
              role="cell"
              className="mt-0.5 flex items-center justify-center text-[13px] font-bold border-t border-[var(--ow-line)]"
              style={{ height: 26, color: ACCENT }}
            >
              {num1(s.target_speed_kn)}
            </div>
          ))}
        </div>

        {/* The pointer from the table to the card on screen: an accent line
            under the column of the step shown, with its tip, or under every
            column for the whole leg. */}
        {phone && (
          <div role="presentation" aria-hidden="true" className="contents">
            <div className="sticky left-0 z-[2] self-stretch" style={LABEL_STICKY_STYLE} />
            {steps.map((_, i) => {
              const on = i === selected;
              return (
                <span
                  key={i}
                  data-step-pointer={on ? "on" : selected == null ? "all" : undefined}
                  className="flex justify-center"
                  style={{
                    height: 9,
                    borderTop: `2px solid ${on || selected == null ? ACCENT : "transparent"}`,
                  }}
                >
                  {on && (
                    <i
                      style={{
                        width: 0,
                        height: 0,
                        borderLeft: "6px solid transparent",
                        borderRight: "6px solid transparent",
                        borderTop: `7px solid ${ACCENT}`,
                      }}
                    />
                  )}
                </span>
              );
            })}
          </div>
        )}
      </div>
    </div>
    {phone && more && (
      <>
        <div
          aria-hidden="true"
          className="absolute right-0 top-0 bottom-0 pointer-events-none"
          style={{ width: FADE_PX, background: "linear-gradient(to right, transparent, var(--ow-bg-2) 78%)" }}
        />
        <button
          type="button"
          aria-label={t("plan.steps.more")}
          title={t("plan.steps.more")}
          onClick={() =>
            scrollerRef.current?.scrollBy?.({ left: MORE_PX, behavior: prefersReducedMotion() ? "auto" : "smooth" })
          }
          className="absolute right-0.5 -top-1.5 z-[3] w-11 h-11 flex items-center justify-center"
        >
          <span
            className="w-[30px] h-[30px] rounded-full flex items-center justify-center"
            style={{
              background: "var(--ow-bg-1)",
              border: "1px solid var(--ow-line-2)",
              boxShadow: "var(--ow-shadow-1)",
              color: ACCENT,
            }}
          >
            <ChevronIcon direction="right" size={12} />
          </span>
        </button>
      </>
    )}
    </div>
  );
}
