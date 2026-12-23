// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import type L from "leaflet";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { addCurrentsChart } from "./currentsChart";
import type { SpeedRaster } from "./speedRasters";

const image = (sourceId: string) => ({ sourceId }) as SpeedRaster;
const drawn = vi.hoisted(() => ({ rasters: (() => []) as () => readonly { sourceId: string }[] }));

vi.mock("./basemapLayer", () => ({
  addBasemap: (_map: unknown, _theme: unknown, styled: (glMap: unknown, theme: string) => void) => {
    const layer = { id: "water", type: "fill", source: "tiles", "source-layer": "water" };
    styled({ getStyle: () => ({ layers: [layer] }), setPaintProperty: () => undefined, getLayer: () => undefined, triggerRepaint: () => undefined }, "light");
    return { vector: true, setTheme: () => undefined };
  },
}));
vi.mock("./speedLayer", () => ({
  addSpeedLayer: (_map: unknown, _water: string, _theme: string, rasters: typeof drawn.rasters) => {
    drawn.rasters = rasters;
    return "current-speeds";
  },
}));
const loads = vi.hoisted(() => ({ atlasDelay: 0 }));
vi.mock("./speedRasters", () => ({
  addSpeedImages: () => () => undefined,
  loadSpeedRasters: () => new Promise((done) => setTimeout(() => done([image("bsh"), image("marc")]), loads.atlasDelay)),
  loadSourceRasters: async (id: string) => [image(id)],
  loadWorldRasters: async () => [image("smoc")],
}));

const map = {
  on: () => undefined,
  getBounds: () => ({ getSouth: () => 48, getWest: () => -5, getNorth: () => 49, getEast: () => -4 }),
} as unknown as L.Map;
const settle = () => new Promise((done) => setTimeout(done, 20));
const order = () => drawn.rasters().map((r) => r.sourceId);

describe("the currents chart", () => {
  beforeEach(() => {
    loads.atlasDelay = 0;
  });

  // The order in which the server answers, whatever the images' arrival.
  it.each([0, 10])("draws the SHOM over the atlases, over the global model (atlases after %i ms)", async (delay) => {
    loads.atlasDelay = delay;
    addCurrentsChart(map, "light");
    await settle();
    expect(order()).toEqual(["smoc", "bsh", "marc", "shom"]);
  });

  it("draws only the source it is given", async () => {
    addCurrentsChart(map, "light", Promise.resolve([image("marc")]));
    await settle();
    expect(order()).toEqual(["marc"]);
  });
});
