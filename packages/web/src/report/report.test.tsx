// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { beforeEach, describe, expect, it } from "vitest";
import { noteLocatedPoint } from "../config/locatedPoint";
import { saveLastSpot } from "../config/lastSpot";
import { APP_VERSION } from "../utils/version";
import type { AnnouncedAt } from "./announced";
import { buildReport, canSend, drawReportNumber, parseSpeed } from "./report";

const HOUR = 3_600_000;
const AT = Date.UTC(2026, 6, 29, 12, 10);
const FIRST = Date.UTC(2026, 6, 28, 0);

const announced: AnnouncedAt = {
  hour: {
    at: Date.UTC(2026, 6, 29, 12),
    speedKn: 3.8421,
    directionToDeg: 350.4,
    source: "shom_c2d_560",
    atlasVersion: null,
    loadedAt: Date.UTC(2026, 6, 29, 11, 0, 0, 123),
    origin: "displayed",
  },
  series: {
    times: Array.from({ length: 60 }, (_, i) => FIRST + i * HOUR),
    speedKn: Array.from({ length: 60 }, (_, i) => i / 3),
    directionToDeg: Array.from({ length: 60 }, () => 350.4),
  },
  turnAt: Date.UTC(2026, 6, 29, 8, 10),
};
const base = { number: "7K2-QF4", lat: 48.043217, lon: -4.731234, at: AT, lang: "fr" as const };

beforeEach(() => localStorage.clear());

describe("a report", () => {
  it("holds the answers, the place, the hour, what was announced, and nothing else", () => {
    const report = buildReport({
      ...base,
      announced,
      answers: { current: "opposite", turn: "earlier", turnGap: "over_1h", method: "by_eye", speed: "2,5", note: "  au milieu " },
    });
    expect(report).toEqual({
      v: 1,
      number: "7K2-QF4",
      lat: 48.04322,
      lon: -4.73123,
      at: "2026-07-29T12:10:00Z",
      answers: {
        current: "opposite", turn: "earlier", turn_gap: "over_1h", method: "by_eye", speed_kn: 2.5, note: "au milieu",
      },
      announced: {
        speed_kn: 3.84,
        direction_to_deg: 350,
        source: "shom_c2d_560",
        atlas_version: null,
        loaded_at: "2026-07-29T11:00:00Z",
        origin: "displayed",
        turn_at: "2026-07-29T08:10:00Z",
      },
      series: expect.anything(),
      app_version: APP_VERSION,
      lang: "fr",
    });
    // Six hours either side, on the hour: 07:00 to 18:00.
    expect(report.series!.start).toBe("2026-07-29T07:00:00Z");
    expect(report.series!.speed_kn).toHaveLength(12);
    expect(report.series!.direction_to_deg).toHaveLength(12);
  });

  it("drops the answers of questions no longer on screen", () => {
    const answers = { current: "weaker", turn: "later", turnGap: "under_1h", seen: "some", toward: "NW" } as const;
    expect(buildReport({ ...base, announced, answers }).answers).toEqual({ current: "weaker", turn: "later", turn_gap: "under_1h" });
    expect(buildReport({ ...base, announced: { ...announced, turnAt: null }, answers }).answers).toEqual({ current: "weaker" });
    const unknown = buildReport({ ...base, announced: null, answers });
    expect(unknown.answers).toEqual({ seen: "some", toward: "NW" });
    expect(unknown.announced).toBeNull();
    expect(unknown.series).toBeNull();
    expect(buildReport({ ...base, announced: null, answers: { seen: "almost_none", toward: "N" } }).answers).toEqual({ seen: "almost_none" });
  });

  it("rounds to a kilometre a place that is the reader's own position", () => {
    saveLastSpot({ name: "moi", latitude: base.lat, longitude: base.lon, located: true });
    expect(buildReport({ ...base, announced: null, answers: {} })).toMatchObject({ lat: 48.04, lon: -4.73 });
    // A place picked elsewhere stays the place picked.
    expect(buildReport({ ...base, lat: 47.5, announced: null, answers: {} }).lat).toBe(47.5);
    // The series of the exact cell would give the place back.
    expect(buildReport({ ...base, announced, answers: {} }).series).toBeNull();
    expect(buildReport({ ...base, lat: 47.5, announced, answers: {} }).series).not.toBeNull();
  });

  it("rounds a place put on one's own dot of the map", () => {
    noteLocatedPoint(43.29612, 5.36987);
    expect(buildReport({ ...base, lat: 43.2965, lon: 5.3701, announced: null, answers: {} })).toMatchObject({ lat: 43.3, lon: 5.37 });
  });

  it("can be sent once something is said of the current", () => {
    expect(canSend({}, announced)).toBe(false);
    expect(canSend({ method: "by_eye", note: "x" }, announced)).toBe(false);
    expect(canSend({ current: "weaker" }, announced)).toBe(true);
    expect(canSend({ turn: "on_time" }, announced)).toBe(true);
    expect(canSend({ turn: "on_time" }, { ...announced, turnAt: null })).toBe(false);
    expect(canSend({ current: "weaker" }, null)).toBe(false);
    expect(canSend({ seen: "some" }, null)).toBe(true);
  });
});

it("reads a speed with a comma or a point, and nothing out of range", () => {
  expect(parseSpeed("2,5")).toBe(2.5);
  expect(parseSpeed(" 2.54 ")).toBe(2.5);
  expect(parseSpeed("3")).toBe(3);
  for (const bad of ["", "abc", "-1", "25", "1e3", "2,5 nds", "Infinity"]) expect(parseSpeed(bad), bad).toBeNull();
});

it("draws numbers that read aloud without a doubt", () => {
  const drawn = Array.from({ length: 300 }, drawReportNumber);
  for (const n of drawn) expect(n).toMatch(/^[2-9A-HJKMNP-Z]{3}-[2-9A-HJKMNP-Z]{3}$/);
  expect(new Set(drawn).size).toBe(300);
});
