// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

/**
 * What the two comparisons share on a phone, where a tap selects and
 * « Retenir » applies: the radio button drawn on a row, and the foot that
 * holds « Retour au plan » and « Retenir ». One look for both axes, the
 * routes (`TrackList`) and the departures (`SlotList`).
 */

import { usePlan } from "../session/planContext";
import { useT } from "../../i18n";

/** Side of the radio button, which the rows indent their sub-lines past. */
export const RADIO_PX = 22;

/** The radio button of a row: drawn only, the row's button is the radio
    for assistive technology. */
export function ChoiceRadio({ checked }: { checked: boolean }) {
  return (
    <span
      aria-hidden="true"
      className="shrink-0 rounded-full flex items-center justify-center"
      style={{
        width: RADIO_PX,
        height: RADIO_PX,
        border: `2px solid ${checked ? "var(--ow-accent)" : "var(--ow-fg-3)"}`,
        background: "var(--ow-bg-1)",
      }}
    >
      {checked && <span className="block rounded-full" style={{ width: 10, height: 10, background: "var(--ow-accent)" }} />}
    </span>
  );
}

/**
 * The foot of a comparison on a phone, held at the bottom of the drawer
 * however far the screen scrolls (mounted by `CompareScreen` around the
 * whole of it): « ‹ Retour au plan », the whole width when alone, and
 * « ✓ Retenir … » beside it once the selection differs from the plan.
 * Nothing under the buttons. Each button takes the width its words need,
 * and a label too long for its half (German at 360 px) goes on two lines
 * rather than losing its end.
 */
export function ChoiceFoot({ retain }: { retain: { label: string; onClick: () => void } | null }) {
  const { t } = useT();
  const { actions } = usePlan();
  return (
    <div
      data-choice-foot=""
      className="sticky bottom-0 z-[3] flex gap-2 px-3 pt-3 pb-3"
      style={{ background: "var(--ow-bg-1)", borderTop: "1px solid var(--ow-line)" }}
    >
      <button
        type="button"
        onClick={actions.closeCompare}
        className="flex-auto min-w-0 h-[50px] rounded-full flex items-center justify-center gap-1.5 px-3 text-[14px] font-semibold"
        style={{ border: "1px solid var(--ow-line-2)", background: "var(--ow-bg-1)", color: "var(--ow-fg-0)" }}
      >
        <svg width="9" height="14" viewBox="0 0 8 13" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" className="shrink-0">
          <path d="M6.5 1.5 1.5 6.5l5 5" />
        </svg>
        <span className="min-w-0 leading-tight text-center">{t("plan.tracks.back")}</span>
      </button>
      {retain && (
        <button
          type="button"
          onClick={retain.onClick}
          className="ow-fade flex-auto min-w-0 h-[50px] rounded-full flex items-center justify-center gap-1.5 px-3 text-[14px] font-bold"
          style={{ background: "var(--ow-accent-strong)", color: "var(--ow-on-accent)", boxShadow: "var(--ow-shadow-1)" }}
        >
          <svg width="15" height="15" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" className="shrink-0">
            <path d="M3 8.5 6.5 12 13 4.5" />
          </svg>
          <span className="min-w-0 leading-tight text-center">{retain.label}</span>
        </button>
      )}
    </div>
  );
}
