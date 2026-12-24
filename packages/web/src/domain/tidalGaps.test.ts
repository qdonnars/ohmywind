// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { describe, expect, it } from "vitest";
import points from "../../../data-adapters/tests/currents/underestimated_points.json";
import { blindPassAt, findUnderestimatedPass, underestimatedPassAt } from "./tidalGaps";
import gaps from "./tidalGaps.json";

describe("the snapshot", () => {
  it("holds passes only: no zone is drawn from the size of a grid", () => {
    expect([...new Set(gaps.features.map((f) => f.properties.kind))].sort()).toEqual(["pass", "underestimated_pass"]);
  });
});

describe("a pass the source cannot see", () => {
  it("is every listed pass within 3 km for a coarse source, unless the pass is served by it", async () => {
    expect((await blindPassAt(56.155, -5.7278, "cmems_nws_1500m", 1500))?.zone).toMatch(/Corryvreckan/);
    // The Pentland Firth and the Mull of Kintyre are served by that atlas.
    expect(await blindPassAt(58.71, -3.21, "cmems_nws_1500m", 1500)).toBeNull();
    expect(await blindPassAt(55.3, -5.8, "cmems_nws_1500m", 1500)).toBeNull();
    // Off Norfolk, no pass at all.
    expect(await blindPassAt(53.415, 1.548, "cmems_nws_1500m", 1500)).toBeNull();
  });

  it("is only the one it was measured blind at for a fine atlas", async () => {
    // Saltstraumen: the snapshot lists NorKyst 800 m as blind (no cell in
    // the 150 m channel); a 160 m nest at the same spot is not listed.
    expect((await blindPassAt(67.2303, 14.6164, "norkyst_lofoten_800m", 800))?.zone).toBe("Saltstraumen");
    expect(await blindPassAt(67.2303, 14.6164, "norkyst_lofoten_160m", 160)).toBeNull();
    // Out in the Vestfjorden the same atlas is fine.
    expect(await blindPassAt(67.5, 13.0, "norkyst_lofoten_800m", 800)).toBeNull();
  });
});

describe("underestimated passes", () => {
  it("names the pass the server names, on the points both read", async () => {
    expect(points.length).toBeGreaterThan(300);
    for (const [lat, lon, source, expected] of points as unknown as [number, number, string, { zone: string; kt: number; r: number } | null][]) {
      const hit = await underestimatedPassAt(lat, lon, source);
      expect(hit && { zone: hit.zone, kt: hit.maxSpringKt, r: hit.ratio }, `${lat},${lon} ${source}`).toEqual(expected);
    }
  });

  it("has nothing to say without a measured source", async () => {
    expect((await underestimatedPassAt(47.6395, -3.2105, "marc_sudbzh_250m"))?.zone).toBe("Barre d'Étel");
    expect(await underestimatedPassAt(47.6395, -3.2105, undefined)).toBeNull();
    expect(await underestimatedPassAt(47.6395, -3.2105, "openmeteo_smoc")).toBeNull();
  });

  it("prefers the strongest published current, then the nearest pass", () => {
    const pass = (name: string, kt: number, lat: number) => ({
      type: "Feature",
      properties: { kind: "underestimated_pass", name, max_spring_kt: kt, underestimated_by: { a_x_250m: 0.2 } },
      geometry: { type: "Point", coordinates: [0, lat] },
    });
    const collection = {
      type: "FeatureCollection",
      features: [pass("Weak, here", 3, 50), pass("Strong, 780 m", 8, 50.007), pass("Strong, 550 m", 8, 49.995), pass("Stronger, 2 km", 9, 50.02)],
    } as unknown as Parameters<typeof findUnderestimatedPass>[3];
    expect(findUnderestimatedPass(50, 0, "a_x_250m", collection)?.zone).toBe("Strong, 550 m");
    expect(findUnderestimatedPass(50, 0, "a_x_250m", collection, 0.3)?.zone).toBe("Weak, here");
  });
});
