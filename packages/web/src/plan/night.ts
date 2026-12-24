// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { fmtClock } from "../domain/datetime";
import { t } from "../i18n";
import type { PassageReport } from "./types";

/**
 * « Départ de nuit : lever du soleil à 08:52 »: the ends of a passage that
 * fall at night, each with the hour that says so. The server decides what
 * night is (`sun.py`, a margin past sunset included); nothing is said about
 * sailing in it.
 *
 * The hour is the one the end is on the wrong side of: the sunrise still to
 * come, else the sunset gone by. Without either the sun does not rise that
 * day, and the line says that.
 */
export function nightAlerts(passage: PassageReport | undefined): string[] {
  const ends = passage?.ends;
  if (!passage || !ends) return [];
  const lines: string[] = [];
  const add = (end: "departure" | "arrival", at: string) => {
    const { night, sun } = ends[end];
    if (!night) return;
    if (!sun) {
      lines.push(t(`panel.results.night.${end}.noSun`));
      return;
    }
    const before = Date.parse(at) < Date.parse(sun.sunrise);
    lines.push(
      before
        ? t(`panel.results.night.${end}.sunrise`, { time: fmtClock(sun.sunrise) })
        : t(`panel.results.night.${end}.sunset`, { time: fmtClock(sun.sunset) }),
    );
  };
  add("departure", passage.departure_time);
  add("arrival", passage.arrival_time);
  return lines;
}
