// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { describe, expect, it } from "vitest";
import { closeSeams, decodePixel, isServed, isUnknown, rampGradient, servedExtent, speedRgb, worldNeeded, type RasterEntry } from "./tidalRaster";

const entry = (over: Partial<RasterEntry>): RasterEntry => ({
  atlas: "FINIS",
  file: "raster/finis.png",
  bounds: [[47, -6], [49, -4]],
  scale: 40,
  ...over,
});

describe("the speed ramp", () => {
  it("goes from pale to dark in the light theme, and from dark to bright in the dark one", () => {
    expect(speedRgb(0, "light")).toEqual([0xea, 0xec, 0xf4]);
    expect(speedRgb(5, "light")).toEqual([0x35, 0x24, 0x7a]);
    expect(speedRgb(0, "dark")).toEqual([0x12, 0x16, 0x1f]);
    expect(speedRgb(5, "dark")).toEqual([0xcf, 0xc6, 0xff]);
  });

  it("is continuous between two stops, and holds its last colour above 5 kt", () => {
    expect(speedRgb(1, "light")).toEqual([0xb4, 0xae, 0xdd]);
    expect(speedRgb(4, "light")).toEqual([0x47, 0x36, 0x90]);
    expect(speedRgb(9, "light")).toEqual(speedRgb(5, "light"));
  });

  it("gives the legend the same stops, on a scale from 0 to 5 kt", () => {
    expect(rampGradient("light")).toContain("#eaecf4 0%");
    expect(rampGradient("light")).toContain("#b4aedd 20%");
    expect(rampGradient("light")).toContain("#35247a 100%");
  });
});

describe("what an image says", () => {
  it("reads a pixel as knots, and zero as no cell", () => {
    expect(decodePixel(0, 40)).toBeNull();
    expect(decodePixel(1, 40)).toBe(0);
    expect(decodePixel(201, 40)).toBe(5);
  });

  it("leaves blank the dead water of a coastal atlas and the weak tide of an open-sea one", () => {
    expect(isServed(entry({ rank: 2 }), 0)).toBe(false);
    expect(isServed(entry({ rank: 2 }), 0.1)).toBe(true);
    expect(isServed(entry({ rank: 1, weak_tide_kt: 1 }), 0.9)).toBe(false);
    expect(isServed(entry({ rank: 1, weak_tide_kt: 1 }), 1)).toBe(true);
  });

  it("tells a current nobody knows from a tide left to the global model", () => {
    expect(isUnknown(entry({ rank: 2 }), 0)).toBe(true);
    expect(isUnknown(entry({ rank: 2 }), 0.1)).toBe(false);
    expect(isUnknown(entry({ rank: 1, weak_tide_kt: 1 }), 0)).toBe(false);
    expect(isUnknown(entry({ atlas: "smoc" }), 0)).toBe(false);
  });
});

describe("the seams between two atlases", () => {
  // Six cells of 1° beside, from 3.5°E, a finer atlas of half a degree: the
  // fourth cell was left out for being touched, half of it is in neither.
  const make = (coarse: number[], fineFrom: number) => {
    const bounds = (west: number, east: number): RasterEntry["bounds"] => [[0, west], [1, east]];
    return [
      { bounds: bounds(0, 6), width: 6, height: 1, values: Uint8Array.from(coarse) },
      { bounds: bounds(fineFrom, fineFrom + 2.5), width: 5, height: 1, values: new Uint8Array(5).fill(90) },
    ];
  };

  it("gives the gap the value of the next cell of its own atlas, never a mix", () => {
    const rasters = make([10, 20, 30, 0, 0, 0], 3.5);
    closeSeams(rasters);
    expect(rasters[0].values[3]).toBe(30);
    expect([...rasters[1].values]).toEqual([90, 90, 90, 90, 90]);
  });

  it("leaves what no finer atlas touches as it is: the source stops there", () => {
    const rasters = make([10, 20, 0, 0, 0, 0], 4.6);
    closeSeams(rasters);
    expect([...rasters[0].values]).toEqual([10, 20, 0, 0, 0, 0]);
  });
});

describe("servedExtent", () => {
  const entry = { atlas: "CMEMS_MED", file: "", bounds: [[30, 0], [40, 10]] as [[number, number], [number, number]], scale: 40, weak_tide_kt: 1 };
  const image = (cells: [number, number, number][]) => {
    const values = new Uint8Array(100 * 100);
    for (const [row, col, kt] of cells) values[row * 100 + col] = 1 + kt * 40;
    return { entry, bounds: entry.bounds, width: 100, height: 100, values };
  };

  it("names the places of a source that only answers in a few narrows", () => {
    const { box, places } = servedExtent(image([[10, 10, 2], [10, 11, 2], [80, 90, 1.5], [50, 50, 0.5]]));
    // The cell under the threshold is the global model's: neither place nor box.
    expect(places).toHaveLength(2);
    expect(places[0][1]).toBeCloseTo(1.1, 5);
    expect(places[0][0]).toBeGreaterThan(38);
    expect(box![0][1]).toBeCloseTo(1.05, 5);
    expect(box![1][1]).toBeCloseTo(9.05, 5);
  });

  it("leaves a wide source without marks, and an empty one without a box", () => {
    const wide = Array.from({ length: 900 }, (_, i): [number, number, number] => [Math.floor(i / 30), i % 30, 2]);
    expect(servedExtent(image(wide)).places).toEqual([]);
    expect(servedExtent(image([]))).toEqual({ box: null, places: [] });
  });
});

describe("worldNeeded", () => {
  const part = (file: string, bounds: RasterEntry["bounds"]) => entry({ file, bounds });
  const world = [part("europe", [[20, -45], [75, 45]]), part("west", [[-75, -180], [80, 0]]), part("east", [[-75, 0], [80, 180]])];
  const files = (view: RasterEntry["bounds"]) => worldNeeded(world, view).map((e) => e.file);

  it("reads Europe alone while the view stays there", () => {
    expect(files([[35, -10], [60, 20]])).toEqual(["europe"]);
  });
  it("adds the half of the world the view goes to", () => {
    expect(files([[38, -76], [42, -70]])).toEqual(["europe", "west"]);
    expect(files([[-42, 172], [-36, 178]])).toEqual(["europe", "east"]);
    expect(files([[-60, -170], [70, 170]])).toEqual(["europe", "west", "east"]);
  });
  it("needs nothing without the manifest", () => {
    expect(worldNeeded([], [[35, -10], [60, 20]])).toEqual([]);
  });
});
