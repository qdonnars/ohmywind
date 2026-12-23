// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import L from "leaflet";
import { CURRENTS_DATA_BASE } from "../api/currentsMap";
import type { ThemeMode } from "../design/useTheme";
import { currentSourceId, type CurrentSourceId } from "../domain/currentSource";
import { decodePixel, isServed, speedRgb, type RasterEntry, type RasterManifest } from "../domain/tidalRaster";

/** One atlas's image: its speeds, and what paints them. */
export interface SpeedRaster {
  entry: RasterEntry;
  sourceId: CurrentSourceId;
  width: number;
  height: number;
  values: Uint8Array;
  painted: Partial<Record<ThemeMode, string>>;
}

/** « CMEMS_MED », « BSH_DB », « FINIS »: the source of an atlas from its
    name. The atlases without a prefix are Ifremer's. */
const atlasSource = (atlas: string): CurrentSourceId => {
  const id = currentSourceId(atlas.toLowerCase());
  return id ?? "marc";
};

async function decode(entry: RasterEntry): Promise<SpeedRaster | null> {
  const img = new Image();
  img.src = CURRENTS_DATA_BASE + entry.file;
  try {
    await img.decode();
  } catch {
    return null;
  }
  const canvas = document.createElement("canvas");
  canvas.width = img.naturalWidth;
  canvas.height = img.naturalHeight;
  const ctx = canvas.getContext("2d");
  if (!ctx) return null;
  ctx.drawImage(img, 0, 0);
  const { data } = ctx.getImageData(0, 0, canvas.width, canvas.height);
  const values = new Uint8Array(canvas.width * canvas.height);
  for (let i = 0; i < values.length; i++) values[i] = data[i * 4];
  return { entry, sourceId: atlasSource(entry.atlas), width: canvas.width, height: canvas.height, values, painted: {} };
}

let loading: Promise<SpeedRaster[]> | null = null;

/** Every atlas image, coarse first as the manifest lists them, once per
    session. Without the manifest the map has no colour, and still works. */
export function loadSpeedRasters(): Promise<SpeedRaster[]> {
  loading ??= (async () => {
    const resp = await fetch(`${CURRENTS_DATA_BASE}raster/rasters.json`);
    if (!resp.ok) throw new Error(`rasters.json: HTTP ${resp.status}`);
    const { rasters } = (await resp.json()) as RasterManifest;
    return (await Promise.all(rasters.map(decode))).filter((r): r is SpeedRaster => r !== null);
  })().catch(() => {
    loading = null;
    return [];
  });
  return loading;
}

/** The image of an atlas in a theme's ramp, as an address Leaflet can draw. */
function paint(raster: SpeedRaster, theme: ThemeMode): string {
  const done = raster.painted[theme];
  if (done !== undefined) return done;
  const { entry, width, height, values } = raster;
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext("2d");
  let url = "";
  if (ctx) {
    // At most 255 speeds in an image: each is coloured once.
    const colors = Array.from({ length: 256 }, (_, v) => {
      const kt = decodePixel(v, entry.scale);
      return kt != null && isServed(entry, kt) ? speedRgb(kt, theme) : null;
    });
    const out = ctx.createImageData(width, height);
    for (let i = 0; i < values.length; i++) {
      const rgb = colors[values[i]];
      if (rgb) out.data.set([rgb[0], rgb[1], rgb[2], 255], i * 4);
    }
    ctx.putImageData(out, 0, 0);
    url = canvas.toDataURL("image/png");
  }
  raster.painted[theme] = url;
  return url;
}

const PANE = "current-speeds";

/** Draws the atlases under everything else on the map, and hands back what
    repaints them when the theme changes. */
export function addSpeedRasters(map: L.Map, rasters: readonly SpeedRaster[], theme: ThemeMode): (next: ThemeMode) => void {
  if (!map.getPane(PANE)) map.createPane(PANE).style.zIndex = "350";
  const layers = rasters.map((raster) => ({
    raster,
    layer: L.imageOverlay(paint(raster, theme), raster.entry.bounds, { opacity: 0.9, interactive: false, pane: PANE }).addTo(map),
  }));
  return (next) => {
    for (const { raster, layer } of layers) layer.setUrl(paint(raster, next));
  };
}
