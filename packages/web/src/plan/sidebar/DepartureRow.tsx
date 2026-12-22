// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { useEffect, useRef, useState, type ReactNode } from "react";
import { TimeAnchorToggle } from "../ModeToggle";
import { usePlan } from "../session/planContext";
import { DepartureSlider } from "./DepartureSlider";
import { capitalise, fmtClock, fmtDay } from "../../domain/datetime";
import {
  isPersoActive,
  isPolarCustomized,
  loadPolarConfig,
  polarFingerprint,
} from "../../config/polarConfig";
import { openSettingsOn } from "../../config/openSettings";
import { useSettingsOpen } from "../../settings/settingsStore";
import { useT } from "../../i18n";

/**
 * The departure of the plan, on a phone: one line under the totals, the
 * clock, « DÉPART » (or « ARRIVÉE » when the plan is anchored on its
 * arrival), the date, and « Modifier » on the right. « Modifier » unfolds
 * under the line what sets the departure, and the boat as a row that opens
 * the settings on « Bateau ». The boat is not on the line itself any more,
 * nor are the recompute and the trash: the map carries « Nouvel itinéraire »,
 * and « Recalculer » sits next to the message that asks for it.
 *
 * From lg up the panel keeps its recap row (`RecapButton`).
 */
export function DepartureRow({
  boatLabel,
  note,
}: {
  boatLabel: string;
  /** A line under the row, in line with the date: the height of water at
      the departure. Not beside « Modifier », where it broke in two on a
      narrow phone. */
  note?: ReactNode;
}) {
  const { t } = useT();
  const { state, actions } = usePlan();
  const { departure, timeAnchor } = state;
  const [open, setOpen] = useState(false);
  const watchBoat = useBoatFromSettings();
  const when = `${capitalise(fmtDay(departure))} · ${fmtClock(departure)}`;

  return (
    <div
      style={{
        background: "var(--ow-bg-0)",
        borderTop: "1px solid var(--ow-line)",
        borderBottom: "1px solid var(--ow-line)",
      }}
    >
      <div className="flex items-center gap-2.5 pt-1.5 pb-1.5 pr-3 pl-4">
        <span aria-hidden="true" className="shrink-0 flex" style={{ color: "var(--ow-accent)" }}>
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
            <circle cx="12" cy="12" r="9" />
            <path d="M12 7v5l3 2" />
          </svg>
        </span>
        <span className="flex-1 min-w-0">
          <span
            className="block text-[10.5px] font-semibold uppercase"
            style={{ letterSpacing: "0.7px", color: "var(--ow-fg-2)" }}
          >
            {t(timeAnchor === "arrival" ? "panel.departure.arrival" : "panel.departure.departure")}
          </span>
          <span
            className="block text-[15px] font-bold whitespace-nowrap overflow-hidden text-ellipsis"
            style={{ fontFamily: "var(--ow-font-mono)", color: "var(--ow-fg-0)" }}
          >
            {when}
          </span>
        </span>
        {/* 44 px under the finger, a 36 px pill on screen. */}
        <button
          type="button"
          aria-expanded={open}
          onClick={() => setOpen((v) => !v)}
          className="shrink-0 h-11 flex items-center"
        >
          <span
            className="h-9 px-3.5 rounded-full flex items-center gap-1.5 text-[13.5px] font-semibold"
            style={{
              border: "1px solid var(--ow-line-2)",
              background: "var(--ow-bg-1)",
              color: "var(--ow-fg-0)",
            }}
          >
            {open ? t("common.close") : t("plan.recap.edit")}
            <svg
              width="10"
              height="10"
              viewBox="0 0 16 16"
              fill="none"
              stroke="currentColor"
              strokeWidth="2.2"
              strokeLinecap="round"
              strokeLinejoin="round"
              aria-hidden="true"
              style={{ transform: open ? "rotate(180deg)" : "none", transition: "transform 150ms ease" }}
            >
              <path d="M3 6l5 5 5-5" />
            </svg>
          </span>
        </button>
      </div>
      {note}
      {open && (
        <div
          className="ow-fade mx-3 mt-0.5 mb-3 p-3 rounded-[14px] space-y-3.5"
          style={{ background: "var(--ow-bg-2)" }}
        >
          <TimeAnchorToggle value={timeAnchor} onChange={actions.setTimeAnchor} />
          <DepartureSlider />
          <button
            type="button"
            onClick={() => {
              watchBoat();
              openSettingsOn("boat");
            }}
            className="w-full min-h-12 flex items-center gap-2.5 px-3 py-1.5 rounded-xl text-left"
            style={{ background: "var(--ow-bg-1)", color: "var(--ow-fg-0)" }}
          >
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="var(--ow-accent)" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" className="shrink-0">
              <path d="M12 3v13M12 3l7 11h-7M12 6 6 14h6M3 17h18l-2 4H5z" />
            </svg>
            <span className="flex-1 min-w-0">
              <span className="block text-[11px]" style={{ color: "var(--ow-fg-2)" }}>
                {t("config.boat.title")}
              </span>
              <span className="block text-sm font-semibold truncate">{boatLabel}</span>
            </span>
            <span className="shrink-0 text-[13px] font-semibold" style={{ color: "var(--ow-accent)" }}>
              {t("common.nav.settings")}
              <span aria-hidden="true"> ›</span>
            </span>
          </button>
        </div>
      )}
    </div>
  );
}

/**
 * The boat picked in the settings opened from the boat row, carried over to
 * the plan when they close. The settings write the boat of the whole app;
 * the plan holds its own copy (`state.archetype`), which the boat picker of
 * the panel used to keep in step and which this row replaces on a phone.
 * Only a boat that changed while they were open moves the plan, through the
 * same two actions the picker used, so closing them untouched leaves the
 * plan fresh.
 */
function useBoatFromSettings(): () => void {
  const { state, actions } = usePlan();
  const settingsOpen = useSettingsOpen();
  // The boat as it stood when the row opened the settings, or null when
  // they were opened from elsewhere.
  const before = useRef<string | null>(null);
  useEffect(() => {
    if (settingsOpen || before.current === null) return;
    const opened = before.current;
    before.current = null;
    const cfg = loadPolarConfig();
    if (polarFingerprint(cfg) === opened) return;
    if (isPersoActive(cfg)) actions.selectPerso();
    else actions.setArchetype(isPolarCustomized(cfg) ? state.archetype : cfg.base);
  }, [settingsOpen, actions, state.archetype]);
  return () => {
    before.current = polarFingerprint(loadPolarConfig());
  };
}
