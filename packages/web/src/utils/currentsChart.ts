// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

/**
 * The chart under the currents page: the basemap brought down to what a sailor
 * finds his way with (land, coast, islands, names), and the speeds on its sea.
 */

import type L from "leaflet";
import type { ExpressionSpecification, Map as MaplibreMap } from "maplibre-gl";
import type { ThemeMode } from "../design/useTheme";
import { SEA } from "../domain/tidalRaster";
import { getLang } from "../i18n";
import { addBasemap } from "./basemapLayer";
import { addSpeedLayer } from "./speedLayer";
import { addSpeedImages, loadSpeedRasters, loadWorldRasters, type SpeedRaster } from "./speedRasters";

interface Inks {
  land: string;
  /** The sea without a colour. A hair of transparency: see ``addSpeedLayer``. */
  sea: string;
  coast: string;
  name: string;
  seaName: string;
  halo: string;
}

const sea = (theme: ThemeMode) => `rgba(${SEA[theme].join(", ")}, 0.996)`;

const INKS: Record<ThemeMode, Inks> = {
  light: {
    land: "#f4f2ea",
    sea: sea("light"),
    coast: "#59606b",
    name: "#1d2129",
    seaName: "#33406b",
    halo: "rgba(255, 255, 255, 0.85)",
  },
  dark: {
    land: "#2b3037",
    sea: sea("dark"),
    coast: "#a3acb8",
    name: "#e3e6eb",
    seaName: "#c3cbe6",
    halo: "rgba(10, 13, 18, 0.85)",
  },
};

/** What stays of the basemap over its ground: the water and the names. */
const KEPT = new Set(["water", "water_name", "place"]);

/** A name in the reader's language where OpenStreetMap has it, else the local
    one, with its Latin form first where it is not in Latin letters. */
function nameIn(lang: string): ExpressionSpecification {
  return [
    "coalesce",
    ["get", `name:${lang}`],
    ["case", ["has", "name:nonlatin"], ["concat", ["get", "name:latin"], "\n", ["get", "name:nonlatin"]], ["get", "name"]],
  ];
}

/** Hands back the layer of the water, null in a style without one. */
function restyle(map: MaplibreMap, theme: ThemeMode): string | null {
  const inks = INKS[theme];
  let water: string | null = null;
  for (const layer of map.getStyle().layers) {
    if (layer.type === "background") {
      map.setPaintProperty(layer.id, "background-color", inks.land);
      continue;
    }
    const of = "source-layer" in layer ? layer["source-layer"] : undefined;
    if (!of || !KEPT.has(of)) {
      map.setLayoutProperty(layer.id, "visibility", "none");
    } else if (layer.type === "fill") {
      water ??= layer.id;
      map.setPaintProperty(layer.id, "fill-color", inks.sea);
      map.setPaintProperty(layer.id, "fill-antialias", true);
    } else if (layer.type === "symbol") {
      if (layer.layout?.["text-field"]) map.setLayoutProperty(layer.id, "text-field", nameIn(getLang()));
      map.setPaintProperty(layer.id, "text-color", of === "place" ? inks.name : inks.seaName);
      map.setPaintProperty(layer.id, "text-halo-color", inks.halo);
      map.setPaintProperty(layer.id, "text-halo-width", 1.5);
      map.setPaintProperty(layer.id, "text-halo-blur", 0);
    }
  }
  return water;
}

/** The Oosterschelde on OpenStreetMap, which files it under the lakes: its
    barrier stands open and the tide runs through (docs/tidal-world/
    zones-inconnues.md). */
const TIDAL_LAKE = 6846427;
const LAKES: ExpressionSpecification = ["all", ["==", ["get", "class"], "lake"], ["!=", ["get", "id"], TIDAL_LAKE]];

/** The shoreline, from the water of the basemap: sharp at every zoom, and
    over the speeds. */
function addCoast(map: MaplibreMap, water: string, speeds: string, theme: ThemeMode): void {
  const from = map.getLayer(water);
  if (!from) return;
  const order = map.getLayersOrder();
  map.addLayer(
    {
      id: "current-coast",
      type: "line",
      source: from.source,
      "source-layer": "water",
      filter: ["!", LAKES],
      layout: { "line-join": "round" },
      paint: {
        "line-color": INKS[theme].coast,
        "line-width": ["interpolate", ["linear"], ["zoom"], 3, 0.5, 6, 0.9, 10, 1.4],
      },
    },
    order[order.indexOf(speeds) + 1],
  );
}

/** The lakes again over the speeds, bare: the nearest cell at sea may be close
    enough to colour one. */
function addLakes(map: MaplibreMap, water: string, speeds: string, theme: ThemeMode): void {
  const from = map.getLayer(water);
  if (!from) return;
  const order = map.getLayersOrder();
  map.addLayer(
    { id: "current-lakes", type: "fill", source: from.source, "source-layer": "water", filter: LAKES, paint: { "fill-color": INKS[theme].sea } },
    order[order.indexOf(speeds) + 1],
  );
}

/** Lays the chart on a map: the speeds of every atlas over those of the global
    model, or only the ones given. The SHOM is left out: its points are often
    more than a kilometre apart and it answers half a kilometre around each, so
    it made a checkerboard over atlases that cover the same water whole. */
export function addCurrentsChart(map: L.Map, theme: ThemeMode, only?: Promise<SpeedRaster[]>): { setTheme: (theme: ThemeMode) => void } {
  let world: readonly SpeedRaster[] = [];
  let atlases: readonly SpeedRaster[] = [];
  let rasters: readonly SpeedRaster[] = [];
  let shown: MaplibreMap | null = null;
  const repaints: ((theme: ThemeMode) => void)[] = [];
  let current = theme;
  let gone = false;
  map.on("unload", () => {
    gone = true;
  });
  const basemap = addBasemap(map, theme, (glMap, styled) => {
    shown = glMap;
    const water = restyle(glMap, styled);
    if (!water) return;
    const speeds = addSpeedLayer(glMap, water, styled, () => rasters);
    addCoast(glMap, water, speeds, styled);
    addLakes(glMap, water, speeds, styled);
  });
  const draw = () => {
    const before = rasters;
    rasters = [...world, ...atlases];
    if (basemap.vector) shown?.triggerRepaint();
    else repaints.push(addSpeedImages(map, rasters.filter((r) => !before.includes(r)), current));
  };
  void (only ?? loadSpeedRasters()).then((all) => {
    if (gone) return;
    atlases = all;
    draw();
  });
  if (!only) {
    const follow = () => {
      const view = map.getBounds();
      void loadWorldRasters([[view.getSouth(), view.getWest()], [view.getNorth(), view.getEast()]]).then((parts) => {
        // Never fewer than before: an answer may come after the next one.
        if (gone || parts.length <= world.length) return;
        // The world's halves under Europe, which is finer to the eye.
        world = [...parts.slice(1), parts[0]];
        draw();
      });
    };
    follow();
    map.on("moveend", follow);
  }
  return {
    setTheme: (next) => {
      current = next;
      basemap.setTheme(next);
      for (const repaint of repaints) repaint(next);
    },
  };
}
