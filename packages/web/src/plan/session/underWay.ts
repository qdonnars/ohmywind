// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import type { PassageReport } from "../types";

/**
 * A plan whose departure has passed is the one being sailed: the reader goes
 * on reading it, with or without a network, until well after the arrival.
 *
 * Read on the passage's own times, which carry their offset: a phone that
 * changes time zone on the way (Cherbourg to Weymouth) stays on the same plan.
 */

const HOUR_MS = 3_600_000;
/** How long past its arrival a plan is still the one under way: half its
    duration again, and never less than this. Boats arrive late. */
const MIN_LATE_MS = 12 * HOUR_MS;

type Times = Pick<PassageReport, "departure_time" | "arrival_time">;

export function hasDeparted(passage: Times, now: number): boolean {
  return Date.parse(passage.departure_time) <= now;
}

export function isUnderWay(passage: Times, now: number): boolean {
  const departure = Date.parse(passage.departure_time);
  const arrival = Date.parse(passage.arrival_time);
  if (!(departure <= now)) return false;
  return now <= arrival + Math.max(MIN_LATE_MS, (arrival - departure) / 2);
}
