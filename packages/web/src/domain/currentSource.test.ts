// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { describe, expect, it } from "vitest";
import { describeCurrentSource, formatGridSize, currentSourceId } from "./currentSource";

describe("describeCurrentSource", () => {
  it("reads the plain Open-Meteo path as SMOC, whatever shape the absence takes", () => {
    expect(describeCurrentSource(undefined, undefined)).toEqual({ kind: "smoc" });
    expect(describeCurrentSource(null, null)).toEqual({ kind: "smoc" });
    expect(describeCurrentSource("", 250)).toEqual({ kind: "smoc" });
  });

  it("reads a SHOM label", () => {
    expect(describeCurrentSource("shom_c2d_558_morbihan", null)).toEqual({ kind: "shom" });
  });

  it("reads a MARC label with the grid size the overlay carried", () => {
    expect(describeCurrentSource("marc_finis_250m", 250)).toEqual({
      kind: "marc",
      resolutionM: 250,
    });
  });

  it("falls back on the label's suffix when the overlay lost the resolution", () => {
    expect(describeCurrentSource("marc_manga_700m", null)).toEqual({
      kind: "marc",
      resolutionM: 700,
    });
    expect(describeCurrentSource("marc_atlne_2000m", undefined)).toEqual({
      kind: "marc",
      resolutionM: 2000,
    });
  });

  it("reads any atlas of the standard format from its pitch suffix", () => {
    // BSH, Copernicus and NorKyst answer with the same label shape as MARC;
    // a 90 m atlas described as the global model got the tidal-gap warning
    // at Cuxhaven with "a 90 m grid that cannot see it".
    expect(describeCurrentSource("bsh_ausalt_90m", 90)).toEqual({ kind: "marc", resolutionM: 90 });
    expect(describeCurrentSource("cmems_nws_1500m", null)).toEqual({ kind: "marc", resolutionM: 1500 });
    expect(describeCurrentSource("norkyst_lofoten_800m", undefined)).toEqual({ kind: "marc", resolutionM: 800 });
  });

  it("lands an unknown label on the most cautious wording", () => {
    expect(describeCurrentSource("openmeteo_smoc", null)).toEqual({ kind: "smoc" });
    expect(describeCurrentSource("marc_mystery", null)).toEqual({ kind: "smoc" });
    expect(describeCurrentSource("somethingelse", 250)).toEqual({ kind: "smoc" });
  });
});

describe("formatGridSize", () => {
  it("writes metres under a kilometre and whole kilometres above", () => {
    expect(formatGridSize(250)).toBe("250 m");
    expect(formatGridSize(700)).toBe("700 m");
    expect(formatGridSize(2000)).toBe("2 km");
  });

  it("keeps an odd size in metres rather than inventing a decimal", () => {
    expect(formatGridSize(1500)).toBe("1500 m");
  });
});

describe("currentSourceId", () => {
  it("names the source behind a label", () => {
    expect(currentSourceId("shom_c2d_558_morbihan")).toBe("shom");
    expect(currentSourceId("marc_finis_250m")).toBe("marc");
    expect(currentSourceId("bsh_db_926m")).toBe("bsh");
    expect(currentSourceId("cmems_nws_1500m")).toBe("cmems_nws");
    expect(currentSourceId("cmems_med_4200m")).toBe("cmems_med");
  });

  it("reads no label as the global model, and does not guess an unknown one", () => {
    expect(currentSourceId(undefined)).toBe("smoc");
    expect(currentSourceId(null)).toBe("smoc");
    expect(currentSourceId("openmeteo_smoc")).toBe("smoc");
    expect(currentSourceId("unknown")).toBeNull();
    expect(currentSourceId("norkyst_lofoten_800m")).toBeNull();
  });
});
