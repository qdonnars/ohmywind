// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

/** Small pieces the three filled views of the panel share. */

import type { CSSProperties } from "react";
import { useT } from "../../i18n";

/** Circular-arrow glyph of the recompute controls. */
export function RefreshIcon({ size }: { size: number }) {
  return (
    // The box is wider than the drawing and centred on it: the arc is a
    // circle of radius 7 that reaches y = -0.3 and x = 0.9 before its
    // stroke, so in a 0 0 16 16 box the top and the left of the round
    // stroke were cut off.
    <svg width={size} height={size} viewBox="-1.3 -2.3 18 18" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M13.5 2.5A7 7 0 1 0 14.5 9" /><path d="M14 1v4h-4" />
    </svg>
  );
}

/** The recompute control of a filled view: an icon button flush right of
    the mode pills (PlanHeaderRow `action`), the width of the trash it
    replaces there. The caller colours it: filled in the mode's accent when
    a recompute is due, muted otherwise, so a fresh result does not invite a
    needless call. It used to be a full-width strip of its own; the row it
    took is the design's "rangée des modes compacte". */
export function RecomputeButton({
  onClick,
  disabled,
  style,
}: {
  onClick: () => void;
  disabled?: boolean;
  style: CSSProperties;
}) {
  const { t } = useT();
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      title={t("panel.parts.recompute")}
      aria-label={t("panel.parts.recompute")}
      className="shrink-0 flex items-center justify-center rounded-lg transition-all"
      style={{ width: 38, height: 34, ...style }}
    >
      <RefreshIcon size={15} />
    </button>
  );
}

/** Spinning arc, the recompute icon's place while a computation runs. */
function SpinnerIcon({ size }: { size: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" aria-hidden="true" className="animate-spin">
      <path d="M12 3a9 9 0 1 0 9 9" />
    </svg>
  );
}

/**
 * « La route a changé » on a phone, in the panel under the departure, in
 * place of the alerts and the legs: the message on the left, « Recalculer »
 * on the right, so the button sits next to what asks for it and the map
 * carries none. Compact on purpose: it has to show whole at the lowest
 * height of the drawer. From lg up the panel keeps its recap row and its
 * placeholder (`StalePlaceholder`).
 */
export function RouteChangedBanner({
  onRecompute,
  busy,
}: {
  onRecompute: () => void;
  busy: boolean;
}) {
  const { t } = useT();
  // The air around it is padding of a wrapper, not margins: the drawer fits
  // itself to its content by the content's box, which a last margin would
  // fall outside of.
  return (
    <div data-stale-banner="" className="px-4 pt-3 pb-3.5">
      <div
        role="status"
        className="ow-fade flex items-center gap-3 py-2.5 pr-2.5 pl-3.5 rounded-[14px]"
        style={{ background: "var(--ow-accent-soft)", border: "1px solid var(--ow-accent-line)" }}
      >
        <div className="flex-1 min-w-0">
          <div className="text-sm font-semibold" style={{ color: "var(--ow-fg-0)" }}>
            {t("plan.stale.title")}
          </div>
          <div className="text-[12.5px] mt-0.5" style={{ color: "var(--ow-fg-1)", lineHeight: 1.4 }}>
            {t("plan.stale.body")}
          </div>
        </div>
        <button
          type="button"
          onClick={onRecompute}
          disabled={busy}
          className="shrink-0 h-11 pl-[13px] pr-4 rounded-[22px] flex items-center gap-[7px] text-sm font-bold disabled:cursor-progress"
          style={{
            background: "var(--ow-accent-strong)",
            color: "var(--ow-on-accent)",
            boxShadow: "var(--ow-shadow-1)",
          }}
        >
          {busy ? <SpinnerIcon size={16} /> : <RefreshIcon size={16} />}
          {t("panel.parts.recompute")}
        </button>
      </div>
    </div>
  );
}

/** "The route moved, the numbers did not." Same shape in both modes. */
export function StalePlaceholder({ children }: { children: string }) {
  return (
    <div
      className="px-4 py-6 text-center text-xs"
      style={{ color: "var(--ow-fg-2)", borderBottom: "1px solid var(--ow-line)" }}
    >
      {children}
    </div>
  );
}

/** Zero-height marker the mobile drawer scrolls to when results land, so the
    recap and the results open the view and the pills plus the Recalculer bar
    stay one scroll-up away. */
export function ResultsAnchor() {
  return <div data-results-anchor />;
}
