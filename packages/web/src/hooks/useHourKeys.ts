// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import type { KeyboardEvent, RefObject } from "react";
import { useT } from "../i18n";

/**
 * The hours of a forecast table, from the keyboard.
 *
 * One stop for the whole table rather than one per column: a week is 168
 * hours, and nobody tabs through that. Left and right walk the hours, Home
 * and End go to the ends, and the picked column is kept in view, clear of the
 * sticky names (`scrollPaddingLeft`, set by `useTimelineScroll`).
 *
 * To spread on the scroller, which the arrows then no longer scroll by
 * themselves: up and down still do.
 */
export function useHourKeys(
  times: string[],
  selectedHour: string | null,
  nowHour: string,
  onSelectHour: (time: string) => void,
  scrollRef: RefObject<HTMLDivElement | null>,
) {
  const { t } = useT();
  const onKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    if (e.target !== e.currentTarget || e.altKey || e.ctrlKey || e.metaKey || times.length === 0) return;
    const last = times.length - 1;
    const picked = selectedHour ? times.indexOf(selectedHour) : -1;
    const from = picked >= 0 ? picked : Math.max(0, times.findIndex((time) => time.startsWith(nowHour)));
    const to = { ArrowLeft: from - 1, ArrowRight: from + 1, Home: 0, End: last }[e.key];
    if (to === undefined) return;
    e.preventDefault();
    const index = Math.min(last, Math.max(0, to));
    onSelectHour(times[index]);
    const headers = scrollRef.current?.querySelectorAll<HTMLElement>('th[scope="col"]');
    headers?.item(index)?.scrollIntoView?.({ block: "nearest", inline: "nearest" });
  };
  return {
    tabIndex: 0,
    role: "group",
    "aria-label": t("explore.timeline.keys"),
    onKeyDown,
    // Clear of the fade on the right edge too.
    style: { scrollPaddingRight: 56 },
  };
}
