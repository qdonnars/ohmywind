// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { describe, expect, it } from "vitest";
import { readCurrentHours } from "./currentHours";

const times = ["2026-12-24T13:00:00+00:00", "2026-12-24T14:00:00+00:00"];
const flow = { speed_kn: [0.4, null], direction_to_deg: [90, null] };
const answer = {
  times,
  current_speed_kn: [0.5, null],
  current_direction_to_deg: [53, null],
  mix: { tide: 1, general: 0.6, waves: 0.7, general_source: "smoc" },
  parts: { tide: flow, general: flow, waves: flow },
};

describe("readCurrentHours", () => {
  it("reads the current and its parts, unknown hours included", () => {
    const hours = readCurrentHours(answer)!;
    expect(hours.times).toEqual(times.map((v) => Date.parse(v)));
    expect(hours.total).toEqual({ speedKn: [0.5, null], toDeg: [53, null] });
    expect(hours.detail?.parts.waves.speedKn).toEqual([0.4, null]);
  });

  it("does without the parts when one is missing or of another length", () => {
    expect(readCurrentHours({ ...answer, parts: { tide: flow, general: flow } })?.detail).toBeUndefined();
    expect(readCurrentHours({ ...answer, parts: { ...answer.parts, waves: { speed_kn: [1], direction_to_deg: [1] } } })?.detail).toBeUndefined();
    expect(readCurrentHours({ ...answer, mix: undefined })?.detail).toBeUndefined();
  });

  it("gives nothing without a current", () => {
    expect(readCurrentHours(null)).toBeNull();
    expect(readCurrentHours({ covered: false })).toBeNull();
    expect(readCurrentHours({ ...answer, current_speed_kn: [null, null] })).toBeNull();
    expect(readCurrentHours({ ...answer, times: ["?", "?"] })).toBeNull();
  });
});
