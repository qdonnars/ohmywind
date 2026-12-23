// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

/**
 * The maximum tidal current images of the currents map: one 8-bit PNG per
 * served atlas (``scripts/build_tidal_world_raster.py``), pixel value
 * ``1 + round(kt * scale)``, 0 for no cell, rows already resampled to Web
 * Mercator. The file carries the speed, not a colour, so the map paints it in
 * the theme's own ramp. For the drawing only: the value of a point is the
 * server's, never read off a pixel.
 */

import type { ThemeMode } from "../design/useTheme";

export interface RasterEntry {
  atlas: string;
  /** Cascade rank of the atlas (3 estuary, 2 coastal, 1 shelf, 0 basin). */
  rank?: number;
  file: string;
  /** ``[[south, west], [north, east]]`` in degrees. */
  bounds: [[number, number], [number, number]];
  scale: number;
  /** Spring current under which the server leaves the point to the global
      model (``serving_policy.weak_tide_kt``); open-sea atlases only. */
  weak_tide_kt?: number;
}

export interface RasterManifest {
  rasters: RasterEntry[];
}

type Rgb = [number, number, number];

/**
 * The ramp of the speed, in knots: violet, which nothing else on the map
 * uses. Strong is dark on the light theme and bright on the dark one: it is
 * the contrast with the sea that says « strong ».
 */
const RAMP_KT = [0, 0.25, 0.5, 1, 1.5, 2, 3, 5] as const;
const RAMP: Record<ThemeMode, readonly string[]> = {
  light: ["#eaecf4", "#e2e2f0", "#d2d0ea", "#b4aedd", "#968bcf", "#796abf", "#5947a5", "#35247a"],
  dark: ["#12161f", "#181a2a", "#211f3d", "#352f63", "#4a4189", "#6357ad", "#8f82d8", "#cfc6ff"],
};

function hexToRgb(color: string): Rgb {
  const n = parseInt(color.slice(1), 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

/** The colour of a speed, continuous between the stops, held at both ends. */
export function speedRgb(kt: number, theme: ThemeMode): Rgb {
  const colors = RAMP[theme];
  if (!(kt > RAMP_KT[0])) return hexToRgb(colors[0]);
  for (let i = 1; i < RAMP_KT.length; i++) {
    if (kt > RAMP_KT[i]) continue;
    const share = (kt - RAMP_KT[i - 1]) / (RAMP_KT[i] - RAMP_KT[i - 1]);
    const [from, to] = [hexToRgb(colors[i - 1]), hexToRgb(colors[i])];
    return from.map((c, k) => Math.round(c + (to[k] - c) * share)) as Rgb;
  }
  return hexToRgb(colors[colors.length - 1]);
}

/** The ramp as a CSS gradient, for the legend. */
export function rampGradient(theme: ThemeMode): string {
  const last = RAMP_KT[RAMP_KT.length - 1];
  const stops = RAMP_KT.map((kt, i) => `${RAMP[theme][i]} ${Math.round((kt / last) * 100)}%`);
  return `linear-gradient(to right, ${stops.join(", ")})`;
}

/** Knots from a pixel value, ``null`` for no cell. */
export function decodePixel(value: number, scale: number): number | null {
  return value > 0 ? (value - 1) / scale : null;
}

/**
 * Dead water of a coastal atlas (rank 2 and up, ``serving_policy``: an M2
 * current under 1 cm/s): the server withholds the current there, so the map
 * draws nothing. The raster rounds to 1/40 kt, so 0.02 kt keeps only the zero
 * cells.
 */
const COASTAL_MIN_RANK = 2;
const DEAD_CURRENT_KT = 0.02;

/**
 * Whether the server answers from this atlas where it holds this speed. It
 * does not in dead water, nor where the tide of an open-sea atlas (rank 0
 * basin or 1 shelf) stays under the threshold its manifest entry carries: the
 * global model answers there, and the map has no colour for it.
 */
export function isServed(entry: RasterEntry, kt: number): boolean {
  if ((entry.rank ?? 0) >= COASTAL_MIN_RANK && kt < DEAD_CURRENT_KT) return false;
  return !(entry.weak_tide_kt != null && kt < entry.weak_tide_kt);
}

/** One atlas's image, decoded: its pixels, and where they are. */
export interface RasterPixels {
  bounds: RasterEntry["bounds"];
  width: number;
  height: number;
  values: Uint8Array;
}

/** Web Mercator, from 0 to 1 across the world, y growing south. */
export const mercatorX = (lon: number) => (lon + 180) / 360;
export const mercatorY = (lat: number) => 0.5 - Math.log(Math.tan(Math.PI / 4 + (lat * Math.PI) / 360)) / (2 * Math.PI);

/**
 * Closes the hairlines between two atlases, in place.
 *
 * The images are cut to be exact complements: a coarse cell goes as soon as a
 * finer atlas touches it, even by a corner. The rest of that cell, which the
 * coarse atlas does serve, is then in neither image, and the sea shows through
 * as a pale line or a staircase along the limit. Such a pixel takes the value
 * of the next cell of its own atlas: one that atlas gives, never a mix of two.
 * Only against a finer atlas, so nothing grows towards the open sea.
 * ``rasters`` go from the coarsest to the finest.
 */
export function closeSeams(rasters: readonly RasterPixels[]): void {
  // Twice: in the corner of a staircase the gap is two coarse cells deep.
  closeOnce(rasters);
  closeOnce(rasters);
}

function closeOnce(rasters: readonly RasterPixels[]): void {
  const frames = rasters.map((r) => {
    const [[south, west], [north, east]] = r.bounds;
    const [x0, y0] = [mercatorX(west), mercatorY(north)];
    return { x0, y0, dx: (mercatorX(east) - x0) / r.width, dy: (mercatorY(south) - y0) / r.height };
  });
  rasters.forEach(({ width, height, values }, i) => {
    const f = frames[i];
    const finerAt = (x: number, y: number) =>
      rasters.some((r, j) => {
        if (j <= i) return false;
        const col = Math.floor((x - frames[j].x0) / frames[j].dx);
        const row = Math.floor((y - frames[j].y0) / frames[j].dy);
        return col >= 0 && row >= 0 && col < r.width && row < r.height && r.values[row * r.width + col] > 0;
      });
    const fills: [number, number][] = [];
    const consider = (col: number, row: number, value: number) => {
      if (col < 0 || row < 0 || col >= width || row >= height || values[row * width + col]) return;
      for (const oy of [-1, 0, 1]) {
        for (const ox of [-1, 0, 1]) {
          if (!finerAt(f.x0 + (col + 0.5 + ox) * f.dx, f.y0 + (row + 0.5 + oy) * f.dy)) continue;
          fills.push([row * width + col, value]);
          return;
        }
      }
    };
    for (let row = 0; row < height; row++) {
      for (let col = 0; col < width; col++) {
        const value = values[row * width + col];
        if (!value) continue;
        consider(col - 1, row, value);
        consider(col + 1, row, value);
        consider(col, row - 1, value);
        consider(col, row + 1, value);
      }
    }
    for (const [at, value] of fills) values[at] = value;
  });
}
