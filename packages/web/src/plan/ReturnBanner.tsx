// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { usePlan } from "./session/planContext";
import { ChevronIcon } from "./compare/icons";
import { trackColorToken, trackName } from "./compare/tracks";
import { useT } from "../i18n";
import { LG_MEDIA_QUERY, useMediaQuery } from "../hooks/useMediaQuery";

/**
 * Over the map while a comparison is open behind the plan: on the left the
 * way back up to it, on the right « Garder », which keeps the option on
 * screen as the plan and closes the comparison. The only thing that tells
 * this plan from an ordinary one.
 *
 * From lg up only. On a phone neither comparison opens its choice in the
 * plan any more: a slot or an option is selected in the list and retained
 * from the comparison's own foot (`ChoiceFoot`), so there is nothing to go
 * back up to.
 */
export function ReturnBanner() {
  const { t, tn } = useT();
  const { state, actions } = usePlan();
  const isDesktop = useMediaQuery(LG_MEDIA_QUERY);
  const { mode, returnTo, windows, tracks, openedTrackId } = state;
  if (!isDesktop || mode !== "single" || returnTo === null) return null;
  const label =
    returnTo === "slots"
      ? t("panel.return.slots", { slots: tn("panel.compare.slots", windows?.length ?? 0) })
      : t("panel.return.tracks", { tracks: tn("panel.compare.tracks", tracks.length) });
  // Which option is on screen, in its colour.
  const openedIndex = tracks.findIndex((track) => track.id === openedTrackId);
  const glass = {
    background: "var(--ow-surface-pop)",
    backdropFilter: "blur(10px)",
    WebkitBackdropFilter: "blur(10px)",
    border: "1px solid var(--ow-line-2)",
    boxShadow: "var(--ow-shadow-1)",
  } as const;
  return (
    <div
      role="status"
      // Hung under the bar over the map, in its middle slot (MapTopBar
      // `under`), which keeps clear of the column of controls on the right.
      className="w-full flex items-center gap-2 pointer-events-none"
    >
      <button
        type="button"
        onClick={() => actions.openCompare(returnTo)}
        aria-label={t("panel.return.back")}
        className="pointer-events-auto flex-1 min-w-0 h-[38px] rounded-full flex items-center gap-1.5 px-3 text-[12.5px] font-semibold"
        style={{ ...glass, color: "var(--ow-fg-0)" }}
      >
        <span className="shrink-0 flex" style={{ color: "var(--ow-fg-1)" }}><ChevronIcon direction="left" size={13} /></span>
        <span className="truncate">{label}</span>
        {openedIndex >= 0 && (
          <span
            className="ml-auto shrink-0 rounded-full px-1.5 text-[10px] font-bold tabular-nums"
            style={{
              fontFamily: "var(--ow-font-mono)",
              color: `var(${trackColorToken(openedIndex)})`,
              border: `1.5px solid var(${trackColorToken(openedIndex)})`,
            }}
          >
            {trackName(tracks[openedIndex], openedIndex)}
          </span>
        )}
      </button>
      <button
        type="button"
        onClick={actions.keepPlan}
        className="pointer-events-auto shrink-0 h-[38px] rounded-full flex items-center gap-1.5 px-3.5 text-[12.5px] font-semibold"
        style={{ background: "var(--ow-accent-strong)", color: "var(--ow-on-accent)", boxShadow: "var(--ow-shadow-1)" }}
      >
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <path d="m5 13 4 4 10-10" />
        </svg>
        {t("panel.return.keep")}
      </button>
    </div>
  );
}
