// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { describe, expect, it } from "vitest";
import { decodePixel, isServed, rampGradient, speedRgb, type RasterEntry } from "./tidalRaster";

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
});
