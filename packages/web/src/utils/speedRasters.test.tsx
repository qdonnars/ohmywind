// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { describe, expect, it } from "vitest";
import { SEA } from "../domain/tidalRaster";
import { rampBytes } from "./speedRasters";

const colour = (rank: number, value: number) => [...rampBytes({ atlas: "FINIS", file: "f.png", bounds: [[47, -6], [49, -4]], scale: 40, rank }, "light").subarray(value * 4, value * 4 + 4)];

describe("the colours of an atlas", () => {
  it("lets the source below show where the atlas has no cell", () => {
    expect(colour(2, 0)[3]).toBe(0);
  });

  it("hides the source below, without a colour of its own, where the current is unknown", () => {
    expect(colour(2, 1)).toEqual([...SEA.light, 255]);
  });

  it("colours a speed", () => {
    expect(colour(2, 201)).toEqual([0x35, 0x24, 0x7a, 255]);
  });
});
