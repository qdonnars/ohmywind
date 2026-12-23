// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { parisIsoToUtcMs, utcMsToParisIso } from "../domain/datetime";
import type { TimezoneMode } from "../hooks/useTimezone";

/**
 * The hour a sailor names, on the clock the tables of the app show.
 *
 * Entered with two lists rather than the browser's time field: that one
 * follows the phone's settings and shows « 02:10 PM » where the rest of the
 * app says 14:10.
 */

export type Day = "today" | "yesterday";

export interface WallTime {
  day: Day;
  hour: number;
  minute: number;
}

/** The minutes offered. Nobody dates a current closer than that. */
export const MINUTE_STEP = 5;

interface Parts {
  y: number;
  /** 0 to 11. */
  m: number;
  d: number;
  hour: number;
  minute: number;
}

function partsOf(ms: number, mode: TimezoneMode): Parts {
  const date = new Date(ms);
  if (mode === "local") {
    return {
      y: date.getFullYear(), m: date.getMonth(), d: date.getDate(), hour: date.getHours(), minute: date.getMinutes(),
    };
  }
  const iso = mode === "utc" ? date.toISOString() : utcMsToParisIso(ms);
  return {
    y: Number(iso.slice(0, 4)),
    m: Number(iso.slice(5, 7)) - 1,
    d: Number(iso.slice(8, 10)),
    hour: Number(iso.slice(11, 13)),
    minute: Number(iso.slice(14, 16)),
  };
}

/** Now, to the step below: never an hour to come. */
export function wallNow(now: number, mode: TimezoneMode): WallTime {
  const { hour, minute } = partsOf(now, mode);
  return { day: "today", hour, minute: Math.floor(minute / MINUTE_STEP) * MINUTE_STEP };
}

export function wallToUtcMs(wall: WallTime, now: number, mode: TimezoneMode): number {
  const { y, m, d } = partsOf(now, mode);
  const day = wall.day === "today" ? d : d - 1;
  if (mode === "local") return new Date(y, m, day, wall.hour, wall.minute).getTime();
  const naive = Date.UTC(y, m, day, wall.hour, wall.minute);
  return mode === "utc" ? naive : parisIsoToUtcMs(new Date(naive).toISOString().slice(0, 16));
}

/** The same time, brought back to now when it is still to come. */
export function notAfterNow(wall: WallTime, now: number, mode: TimezoneMode): WallTime {
  const latest = wallNow(now, mode);
  if (wall.day === "yesterday") return wall;
  if (wall.hour < latest.hour) return wall;
  if (wall.hour === latest.hour && wall.minute <= latest.minute) return wall;
  return latest;
}
