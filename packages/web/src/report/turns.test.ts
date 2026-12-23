// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { describe, expect, it } from "vitest";
import { lastRegularTurn, type CurrentSeries } from "./turns";

const HOUR = 3_600_000;
const T0 = Date.UTC(2026, 6, 29, 0);
const TIDE_H = 12.42;

/** Four days of an hourly stream given by its east and north parts. */
function stream(f: (h: number) => [east: number, north: number]): CurrentSeries {
  const out: CurrentSeries = { times: [], speedKn: [], directionToDeg: [] };
  for (let h = -48; h <= 48; h++) {
    const [e, n] = f(h);
    out.times.push(T0 + h * HOUR);
    out.speedKn.push(Math.hypot(e, n));
    out.directionToDeg.push(((Math.atan2(e, n) * 180) / Math.PI + 360) % 360);
  }
  return out;
}
const wave = (h: number) => Math.sin((h / TIDE_H) * 2 * Math.PI);

describe("lastRegularTurn", () => {
  it("finds the last change of a stream that runs one way then the other", () => {
    // Changes at 0, 6.21, 12.42 h…
    const s = stream((h) => [0.5 * wave(h), 4 * wave(h)]);
    const at = lastRegularTurn(s, T0 + 14 * HOUR)!;
    expect(Math.abs(at - (T0 + TIDE_H * HOUR))).toBeLessThanOrEqual(10 * 60_000);
    // To ten minutes, the precision an hourly series can bear.
    expect(at % (10 * 60_000)).toBe(0);
  });

  it("takes the one just past, not the one to come", () => {
    const s = stream((h) => [0, 4 * wave(h)]);
    const before = lastRegularTurn(s, T0 + 6 * HOUR)!;
    const after = lastRegularTurn(s, T0 + 6.5 * HOUR)!;
    expect(Math.round((before - T0) / HOUR)).toBe(0);
    expect(Math.round((after - T0) / HOUR)).toBe(6);
  });

  it("accepts an estuary, where one side of the tide is longer", () => {
    const s = stream((h) => [2 * wave(h) + 0.5, 0]);
    expect(lastRegularTurn(s, T0 + 9 * HOUR)).not.toBeNull();
  });

  it.each<[string, (h: number) => [number, number]]>([
    ["weakens without turning, as in a strait", (h) => [3 + 2 * wave(h), 0]],
    ["goes round without stopping, as off a cape", (h) => [3 * wave(h), 3 * wave(h + TIDE_H / 4)]],
    ["turns once a day", (h) => [2 * Math.sin((h / 24.84) * 2 * Math.PI), 0]],
    ["is a drift that flickers", (h) => [Math.sin(h * 2.1) * 0.6, 0]],
    ["is too weak to be seen", (h) => [0.15 * wave(h), 0]],
    ["does not exist", () => [0, 0]],
  ])("does not ask where the current %s", (_name, f) => {
    expect(lastRegularTurn(stream(f), T0 + 5 * HOUR)).toBeNull();
  });

  it("does not ask when the series does not reach back to the change", () => {
    const s = stream((h) => [0, 4 * wave(h)]);
    const from = s.times.findIndex((t) => t >= T0 + 1 * HOUR);
    const cut = {
      times: s.times.slice(from),
      speedKn: s.speedKn.slice(from),
      directionToDeg: s.directionToDeg.slice(from),
    };
    expect(lastRegularTurn(cut, T0 + 3 * HOUR)).toBeNull();
    expect(lastRegularTurn(cut, T0 + 8 * HOUR)).not.toBeNull();
    expect(lastRegularTurn({ times: [], speedKn: [], directionToDeg: [] }, T0)).toBeNull();
  });
});
