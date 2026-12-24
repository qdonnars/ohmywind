// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { describe, expect, it } from "vitest";
import type { MarineHourly } from "../types";
import { currentAtPresent, shareOfHour } from "./marineNow";

const none = [null, null, null];
const marine: MarineHourly = {
  time: ["2026-12-24T13:00", "2026-12-24T14:00", "2026-12-24T15:00"],
  wave_height_m: none,
  wave_period_s: none,
  wave_direction_deg: none,
  current_speed_kn: [2, 1, 3],
  current_direction_to_deg: [180, 0, 0],
  tide_height_m: none,
};
// Paris is one hour ahead in winter.
const at = (hhmm: string) => Date.parse(`2026-12-24T${hhmm}:00Z`);

describe("currentAtPresent", () => {
  it("brings the hour under way to this minute: at 13:55 the stream has turned", () => {
    const now = currentAtPresent(marine, at("12:55"));
    expect(now.current_speed_kn[0]).toBeCloseTo(0.75);
    expect(now.current_direction_to_deg[0]).toBeCloseTo(0);
    expect(now.current_speed_kn.slice(1)).toEqual([1, 3]);
    expect(marine.current_speed_kn[0]).toBe(2);
  });

  it("leaves the series alone at its end, outside it and next to an unknown hour", () => {
    expect(currentAtPresent(marine, at("14:30"))).toBe(marine);
    expect(currentAtPresent(marine, at("20:30"))).toBe(marine);
    const hole = { ...marine, current_speed_kn: [2, null, 3] };
    expect(currentAtPresent(hole, at("12:30"))).toBe(hole);
  });

  it("knows how much of the hour is gone", () => {
    expect(shareOfHour(at("12:45"))).toBeCloseTo(0.75);
  });
});
