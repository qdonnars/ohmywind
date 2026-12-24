// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

/**
 * The known passes no fine source serves, and those a source reads too low.
 *
 * The same snapshot the server ships (``openwind_data/currents/tidal_gaps.geojson``).
 * A ``pass`` takes the current of a source that cannot see it away: "unknown".
 * An ``underestimated_pass`` was compared: a served source, fine or coarse,
 * holds under 60 % of the published current there, the values stay on screen
 * with the published figure beside them. Anywhere else nothing was compared,
 * the source is trusted, and nothing is said from the size of its grid.
 * Loaded on first use, since most spots never need it.
 */
import type { Feature, FeatureCollection, Geometry, Point, Polygon, MultiPolygon } from "geojson";

import { describeCurrentSource } from "./currentSource";

interface BlindPass {
  zone: string;
  maxSpringKt: number | null;
  distanceKm: number;
}

interface PassProps {
  kind: "pass";
  name: string;
  max_spring_kt: number | null;
  unresolved_by?: string[];
  served_by?: string[];
}

type GapProps =
  | PassProps
  | { kind: "underestimated_pass"; name: string; max_spring_kt: number; underestimated_by: Record<string, number> };

export interface UnderestimatedPass {
  zone: string;
  /** The published spring current. */
  maxSpringKt: number;
  /** What the source holds of it at springs, 0 to 0.6. */
  ratio: number;
}

/** The global model's name in the snapshot. A spot's currents carry no label
    when they are its own: read as "no source", a pass it serves was withheld. */
export const GLOBAL_CURRENT_SOURCE = "openmeteo_smoc";

/** The blind spot of a grid around a channel it does not resolve; the server's rule. */
const UNRESOLVED_RADIUS_KM = 3;
/** The ratio is measured within 500 m of the pass: it speaks of a spot next to it, no further. */
const UNDERESTIMATED_RADIUS_KM = 1;

let loading: Promise<FeatureCollection<Geometry, GapProps>> | null = null;
function load(): Promise<FeatureCollection<Geometry, GapProps>> {
  loading ??= import("./tidalGaps.json").then((m) => (m.default ?? m) as unknown as FeatureCollection<Geometry, GapProps>);
  return loading;
}

function kmBetween(lat1: number, lon1: number, lat2: number, lon2: number): number {
  return Math.hypot((lat2 - lat1) * 111, (lon2 - lon1) * 111 * Math.cos(((lat1 + lat2) / 2) * (Math.PI / 180)));
}

function inRing(x: number, y: number, ring: number[][]): boolean {
  let inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const [xi, yi] = ring[i];
    const [xj, yj] = ring[j];
    if (yi > y !== yj > y && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) inside = !inside;
  }
  return inside;
}

function inPolygon(x: number, y: number, coords: number[][][]): boolean {
  return inRing(x, y, coords[0]) && !coords.slice(1).some((h) => inRing(x, y, h));
}

export function inGeometry(lon: number, lat: number, g: Geometry): boolean {
  if (g.type === "Polygon") return inPolygon(lon, lat, (g as Polygon).coordinates);
  if (g.type === "MultiPolygon") return (g as MultiPolygon).coordinates.some((c) => inPolygon(lon, lat, c));
  return false;
}

/** The nearest pass within the blind spot that `misses` holds for. */
function nearestPass(lat: number, lon: number, gaps: FeatureCollection<Geometry, GapProps>, misses: (p: PassProps) => boolean): BlindPass | null {
  let best: BlindPass | null = null;
  for (const f of gaps.features) {
    if (f.properties.kind !== "pass" || !misses(f.properties)) continue;
    const [plon, plat] = (f as Feature<Point>).geometry.coordinates;
    const km = kmBetween(lat, lon, plat, plon);
    if (km <= UNRESOLVED_RADIUS_KM && (!best || km < best.distanceKm)) {
      best = { zone: f.properties.name, maxSpringKt: f.properties.max_spring_kt, distanceKm: km };
    }
  }
  return best;
}

/**
 * The pass within 3 km that the source behind a spot's currents cannot see,
 * the server's ``unknown_pass_along`` rule: a fine atlas only where the map
 * builder measured it blind, any coarser source (the 8 km global model, a
 * 2 km atlas) at every listed pass, since the list holds the passes no fine
 * source serves. There the honest answer is "unknown", not a number. Not for
 * a source the pass is ``served_by``: weak or not, nothing says its stream
 * runs the wrong way, so the value stays.
 */
export async function blindPassAt(lat: number, lon: number, source: string | null | undefined, resolutionM: number | null | undefined): Promise<BlindPass | null> {
  const kind = describeCurrentSource(source, resolutionM);
  if (kind.kind === "shom") return null;
  const fine = kind.kind === "marc" && kind.resolutionM <= 1000;
  return nearestPass(lat, lon, await load(), (p) => {
    if (source && p.served_by?.includes(source)) return false;
    return !fine || (!!source && !!p.unresolved_by?.includes(source));
  });
}

/**
 * The pass within `radiusKm` whose current `source` reads too low, by the
 * server's own ``underestimated_pass_along``: the strongest published
 * current first, since that is the figure to hear, then the nearest. Same
 * ruler too (the longitudes scaled at the spot's latitude), so the two never
 * disagree at the edge; ``underestimated_points.json`` holds them together.
 */
export function findUnderestimatedPass(lat: number, lon: number, source: string, gaps: FeatureCollection<Geometry, GapProps>, radiusKm = UNDERESTIMATED_RADIUS_KM): UnderestimatedPass | null {
  const kLon = 111 * Math.cos(lat * (Math.PI / 180));
  let best: (UnderestimatedPass & { km: number }) | null = null;
  for (const f of gaps.features) {
    if (f.properties.kind !== "underestimated_pass") continue;
    const { name, max_spring_kt: kt, underestimated_by: by } = f.properties;
    if (!Object.hasOwn(by, source)) continue;
    const [plon, plat] = (f as Feature<Point>).geometry.coordinates;
    const km = Math.hypot((plat - lat) * 111, (plon - lon) * kLon);
    if (km > radiusKm) continue;
    if (!best || kt > best.maxSpringKt || (kt === best.maxSpringKt && km < best.km)) {
      best = { zone: name, maxSpringKt: kt, ratio: by[source], km };
    }
  }
  return best && { zone: best.zone, maxSpringKt: best.maxSpringKt, ratio: best.ratio };
}

/** The global model was never measured there: no source, no answer. */
export async function underestimatedPassAt(lat: number, lon: number, source: string | null | undefined): Promise<UnderestimatedPass | null> {
  return source ? findUnderestimatedPass(lat, lon, source, await load()) : null;
}
