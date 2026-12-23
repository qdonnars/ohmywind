// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import L from "leaflet";
import { CURRENTS_DATA_BASE } from "../api/currentsMap";
import type { ThemeMode } from "../design/useTheme";
import { currentSourceId, type CurrentSourceId } from "../domain/currentSource";
import { closeSeams, decodePixel, isServed, isUnknown, SEA, speedRgb, worldNeeded, type RasterEntry, type RasterManifest, type RasterPixels } from "../domain/tidalRaster";

/** One atlas's image and the source it is from. */
export interface SpeedRaster extends RasterPixels {
  entry: RasterEntry;
  sourceId: CurrentSourceId;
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
  return { entry, sourceId: atlasSource(entry.atlas), bounds: entry.bounds, width: canvas.width, height: canvas.height, values };
}

async function readManifest(file: string): Promise<RasterManifest> {
  const resp = await fetch(`${CURRENTS_DATA_BASE}raster/${file}`);
  if (!resp.ok) throw new Error(`${file}: HTTP ${resp.status}`);
  return (await resp.json()) as RasterManifest;
}

const decodeAll = async (entries: readonly RasterEntry[]) => (await Promise.all(entries.map(decode))).filter((r): r is SpeedRaster => r !== null);

let atlases: Promise<SpeedRaster[]> | null = null;
let others: Promise<RasterManifest> | null = null;

/** Every atlas image, coarse first as the manifest lists them, once per
    session. Without the manifest the map has no colour, and still works. */
export function loadSpeedRasters(): Promise<SpeedRaster[]> {
  atlases ??= (async () => {
    const decoded = await decodeAll((await readManifest("rasters.json")).rasters);
    closeSeams(decoded);
    return decoded;
  })().catch(() => {
    atlases = null;
    return [];
  });
  return atlases;
}

/** The images of what is no atlas: the SHOM, and the global model. */
function readOthers(): Promise<RasterManifest> {
  others ??= readManifest("sources.json").catch(() => {
    others = null;
    return { rasters: [] };
  });
  return others;
}

/** What a source of the list serves, as images. */
export async function loadSourceRasters(id: CurrentSourceId): Promise<SpeedRaster[]> {
  if (id !== "shom" && id !== "smoc") return (await loadSpeedRasters()).filter((r) => r.sourceId === id);
  return decodeAll((await readOthers()).rasters.filter((r) => r.atlas === id));
}

const parts = new Map<string, Promise<SpeedRaster | null>>();

/** The global model over a view, to go under the atlases: Europe at once, the
    rest of the world only for who goes there. */
export async function loadWorldRasters(view: RasterEntry["bounds"]): Promise<SpeedRaster[]> {
  const needed = worldNeeded((await readOthers()).world ?? [], view);
  const read = needed.map((entry) => {
    const known = parts.get(entry.file) ?? decode(entry);
    parts.set(entry.file, known);
    return known;
  });
  return (await Promise.all(read)).filter((r): r is SpeedRaster => r !== null);
}

/** The colour of each pixel value of an atlas, four bytes each: transparent
    for no cell, and for a speed the server does not serve from it; the bare
    sea where it answers that it knows no current. */
export function rampBytes(entry: RasterEntry, theme: ThemeMode): Uint8Array {
  const out = new Uint8Array(256 * 4);
  for (let v = 0; v < 256; v++) {
    const kt = decodePixel(v, entry.scale);
    if (kt == null) continue;
    if (isUnknown(entry, kt)) out.set([...SEA[theme], 255], v * 4);
    else if (isServed(entry, kt)) out.set([...speedRgb(kt, theme), 255], v * 4);
  }
  return out;
}

/** The image of an atlas in a theme's ramp, as an address Leaflet can draw. */
function paint({ entry, width, height, values }: SpeedRaster, theme: ThemeMode): string {
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext("2d");
  if (!ctx) return "";
  const ramp = rampBytes(entry, theme);
  const out = ctx.createImageData(width, height);
  for (let i = 0; i < values.length; i++) {
    if (values[i]) out.data.set(ramp.subarray(values[i] * 4, values[i] * 4 + 4), i * 4);
  }
  ctx.putImageData(out, 0, 0);
  return canvas.toDataURL("image/png");
}

const PANE = "current-speeds";

/** Which image goes over which, whatever the order they come in. */
const depth = (id: CurrentSourceId) => (id === "smoc" ? 1 : id === "shom" ? 3 : 2);

/** The atlases as plain images over the map, where the basemap has no style to
    draw them into (no WebGL2). Hands back what repaints them for a theme. */
export function addSpeedImages(map: L.Map, rasters: readonly SpeedRaster[], theme: ThemeMode): (next: ThemeMode) => void {
  if (!map.getPane(PANE)) map.createPane(PANE).style.zIndex = "350";
  const layers = rasters.map((raster) => ({
    raster,
    layer: L.imageOverlay(paint(raster, theme), raster.entry.bounds, { opacity: 0.9, interactive: false, pane: PANE, zIndex: depth(raster.sourceId) }).addTo(map),
  }));
  return (next) => {
    for (const { raster, layer } of layers) layer.setUrl(paint(raster, next));
  };
}
