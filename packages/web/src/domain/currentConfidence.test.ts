// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { describe, expect, it } from "vitest";
import { readConfidence } from "./currentConfidence";

describe("readConfidence", () => {
  it("reads the server's block as it is, and works nothing out", () => {
    expect(
      readConfidence({ place: "Raz de Sein", basis: "published", speed: { level: "good", error_pct: 20 }, timing: { level: "fair" } }),
    ).toEqual({ place: "Raz de Sein", speed: { level: "good", errorPct: 20 }, timing: { level: "fair" } });
    expect(readConfidence({ place: "Teignouse", speed: { level: "poor", error_pct: 100, error_over: true } })).toEqual({
      place: "Teignouse",
      speed: { level: "poor", errorPct: 100, errorOver: true },
    });
  });

  it("keeps that our value is under the reference", () => {
    expect(readConfidence({ speed: { level: "fair", under: true } })).toEqual({ speed: { level: "fair", under: true } });
  });

  it("keeps one of the two when only one was assessed", () => {
    expect(readConfidence({ timing: { level: "good" } })).toEqual({ timing: { level: "good" } });
    expect(readConfidence({ speed: { level: "fair" }, timing: { level: "later" } })).toEqual({ speed: { level: "fair" } });
  });

  it("takes anything it cannot read for « not assessed »", () => {
    for (const raw of [undefined, null, "high", 3, {}, { speed: { level: "medium" } }, { place: "X" }]) {
      expect(readConfidence(raw)).toBeUndefined();
    }
  });
});
