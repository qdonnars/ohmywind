// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import type { MarineHourly } from "../types";
import { between } from "./currentHours";
import { nowParisHourPrefix } from "./datetime";

const HOUR_MS = 3_600_000;

/** How much of the hour under way is behind us, 0 to 1. */
export function shareOfHour(now: number = Date.now()): number {
  return (now % HOUR_MS) / HOUR_MS;
}

/**
 * The series with the current of the hour under way brought to this minute,
 * for the column the tables name « Maint. »: near slack water the stream has
 * often turned since the hour struck.
 */
export function currentAtPresent(marine: MarineHourly, now: number = Date.now()): MarineHourly {
  const i = marine.time.findIndex((t) => t.startsWith(nowParisHourPrefix(now)));
  if (i < 0 || i + 1 >= marine.time.length) return marine;
  const { current_speed_kn: speed, current_direction_to_deg: to } = marine;
  const at = between([speed[i], to[i]], [speed[i + 1], to[i + 1]], shareOfHour(now));
  if (!at) return marine;
  const put = (series: (number | null)[], v: number) => series.map((old, k) => (k === i ? v : old));
  return { ...marine, current_speed_kn: put(speed, at[0]), current_direction_to_deg: put(to, at[1]) };
}
