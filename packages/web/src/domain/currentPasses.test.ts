// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { describe, expect, it } from "vitest";
import { nearestWithin, passAt, readPasses, readServedSources, visibleChips } from "./currentPasses";
import { CURRENT_SOURCE_IDS } from "./currentSource";

const FILE = {
  passes: [
    { name: "A", lat: 48, lon: -5, source: "shom_c2d_x", peak_kt: 5, confidence: { place: "A", speed: { level: "good", error_pct: 20 } } },
    { name: "B", lat: 47.6, lon: -3.2, source: "marc_sudbzh_250m", unknown: { reason: "too_weak" } },
    { name: "C", lat: 47, lon: -3 },
    { name: "no position" },
    null,
  ],
};

describe("passes.json", () => {
  it("reads assessed, unknown and plain passes, and drops what it cannot read", () => {
    expect(readPasses(FILE)).toEqual([
      { name: "A", lat: 48, lon: -5, source: "shom_c2d_x", peakKt: 5, confidence: { place: "A", speed: { level: "good" } } },
      { name: "B", lat: 47.6, lon: -3.2, source: "marc_sudbzh_250m", unknown: "too_weak" },
      { name: "C", lat: 47, lon: -3 },
    ]);
  });

  it("is no error when it is missing", () => {
    expect(readPasses(null)).toEqual([]);
    expect(readPasses({ passes: "later" })).toEqual([]);
  });

  it("knows a pass from its very position, not from its surroundings", () => {
    const passes = readPasses(FILE);
    expect(passAt(48.001, -5.001, passes)?.name).toBe("A");
    expect(passAt(48.01, -5, passes)).toBeNull();
  });
});

describe("served_sources.json", () => {
  it("keeps the file's order and its counts", () => {
    const sources = readServedSources({
      sources: [
        { id: "cmems_nws", labels: ["cmems_nws_1500m"], origin: "computed", counts: { good: 3, fair: 2, poor: 1, unknown: 1 } },
        { id: "smoc", origin: "direct", counts: { good: 0, fair: 0, poor: 0, unknown: 0 } },
        { id: "marc", labels: ["marc_manga_700m", "marc_atlne_2000m", "marc_finis_250m"], origin: "computed" },
        { id: "a later one" },
      ],
    });
    expect(sources.map((s) => s.id)).toEqual(["cmems_nws", "smoc", "marc"]);
    expect(sources.map((s) => s.resolutionM)).toEqual([[1500, 1500], undefined, [250, 2000]]);
    expect(sources[0].counts).toEqual({ good: 3, fair: 2, poor: 1, unknown: 1 });
  });

  it("lists the sources we know without the file, and claims nothing about what was assessed", () => {
    const sources = readServedSources(null);
    expect(sources.map((s) => s.id)).toEqual([...CURRENT_SOURCE_IDS]);
    expect(sources.every((s) => s.counts === undefined)).toBe(true);
  });
});

describe("the passes on the map", () => {
  it("gives a touch to the nearest pass under 20 pixels, else to the sea", () => {
    const items = [
      { x: 100, y: 100, id: 1 },
      { x: 115, y: 100, id: 2 },
    ];
    expect(nearestWithin({ x: 110, y: 100 }, items, 20)?.id).toBe(2);
    expect(nearestWithin({ x: 100, y: 120 }, items, 20)).toBeNull();
  });

  it("keeps the selected chip, then the strongest, where several overlap", () => {
    const chip = (x: number, peakKt: number, selected = false) => ({ x, y: 0, width: 32, height: 17, peakKt, selected });
    const [weak, strong, far] = [chip(0, 2), chip(10, 5), chip(200, 0)];
    expect([...visibleChips([weak, strong, far])]).toEqual([strong, far]);
    const chosen = { ...weak, selected: true };
    expect([...visibleChips([chosen, strong, far])]).toEqual([chosen, far]);
  });
});
