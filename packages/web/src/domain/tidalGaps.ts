// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

/**
 * Where tidal currents are probably strong and no fine source is served.
 *
 * The same snapshot the server ships (``openwind_data/currents/tidal_gaps.geojson``):
 * the known passes of the European target area without a fine or medium
 * current source, and the zones over 1.5 kt reconstructed from the 2 km
 * atlas that no fine atlas covers. The explore view asks it for a spot whose
 * currents come from the global model, so the small print under the
 * currents table can warn before the numbers are believed. It also lists the
 * passes a served source, fine or coarse, reads under 60 % of the published
 * current (``underestimated_pass``): there the values stay on screen, with
 * the published figure beside them. Loaded on first use, since most spots
 * never need it.
 */
import type { Feature, FeatureCollection, Geometry, Point, Polygon, MultiPolygon } from "geojson";

import { describeCurrentSource } from "./currentSource";

export interface TidalGap {
  zone: string;
  maxSpringKt: number | null;
  kind: "pass" | "mask";
  distanceKm: number;
}

type GapProps =
  | { kind: "mask"; threshold_kt: number }
  | { kind: "pass"; name: string; max_spring_kt: number | null; unresolved_by?: string[]; served_by?: string[] }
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

/** A pass influences the flow around it; 15 km matches the server's rule. */
const PASS_RADIUS_KM = 15;
/** The blind spot of a fine grid around a channel it does not resolve; the server's rule too. */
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

/** Pure lookup over an already loaded collection; ``tidalGapAt`` is the async front. */
export function findTidalGap(lat: number, lon: number, gaps: FeatureCollection<Geometry, GapProps>, passRadiusKm = PASS_RADIUS_KM): TidalGap | null {
  let best: TidalGap | null = null;
  for (const f of gaps.features) {
    if (f.properties.kind !== "pass") continue;
    const [plon, plat] = (f as Feature<Point>).geometry.coordinates;
    const km = kmBetween(lat, lon, plat, plon);
    if (km <= passRadiusKm && (!best || km < best.distanceKm)) {
      best = { zone: f.properties.name, maxSpringKt: f.properties.max_spring_kt, kind: "pass", distanceKm: km };
    }
  }
  if (best) return best;
  for (const f of gaps.features) {
    if (f.properties.kind === "mask" && inGeometry(lon, lat, f.geometry)) {
      return { zone: "", maxSpringKt: null, kind: "mask", distanceKm: 0 };
    }
  }
  return null;
}

export async function tidalGapAt(lat: number, lon: number): Promise<TidalGap | null> {
  return findTidalGap(lat, lon, await load());
}

/**
 * The nearest pass within `radiusKm` that the atlas behind `source` misses:
 * the map builder measured its maximum there at under half the published
 * spring current (an 800 m grid has no cell in a 150 m channel), so a fine
 * pitch does not clear the warning. Pure lookup over a loaded collection.
 */
export function findUnresolvedPass(lat: number, lon: number, source: string, gaps: FeatureCollection<Geometry, GapProps>, radiusKm = UNRESOLVED_RADIUS_KM): TidalGap | null {
  let best: TidalGap | null = null;
  for (const f of gaps.features) {
    if (f.properties.kind !== "pass" || !f.properties.unresolved_by?.includes(source)) continue;
    const [plon, plat] = (f as Feature<Point>).geometry.coordinates;
    const km = kmBetween(lat, lon, plat, plon);
    if (km <= radiusKm && (!best || km < best.distanceKm)) {
      best = { zone: f.properties.name, maxSpringKt: f.properties.max_spring_kt, kind: "pass", distanceKm: km };
    }
  }
  return best;
}

/**
 * Whether the currents shown for a spot deserve the tidal-gap warning: they
 * come from the global model (or from nothing) and the spot sits in a gap,
 * or from a fine atlas beside a pass it is blind to.
 */
export async function tidalGapForSource(lat: number, lon: number, source: string | null | undefined, resolutionM: number | null | undefined): Promise<TidalGap | null> {
  const kind = describeCurrentSource(source, resolutionM, null);
  if (kind.kind === "shom") return null;
  if (kind.kind === "marc" && kind.resolutionM <= 1000) {
    return source ? findUnresolvedPass(lat, lon, source, await load()) : null;
  }
  return tidalGapAt(lat, lon);
}

/**
 * The pass within 3 km that the source behind a spot's currents cannot see,
 * the server's ``unknown_pass_along`` rule: a fine atlas only where the map
 * builder measured it blind, any coarser source (the 8 km global model, a
 * 2 km atlas) at every listed pass, since the list holds the passes no fine
 * source serves. There the honest answer is "unknown", not a number. Not for
 * a source the pass is ``served_by``: weak or not, nothing says its stream
 * runs the wrong way, so the value stays, with its warning.
 */
export async function blindPassAt(lat: number, lon: number, source: string | null | undefined, resolutionM: number | null | undefined): Promise<TidalGap | null> {
  const kind = describeCurrentSource(source, resolutionM, null);
  if (kind.kind === "shom") return null;
  const all = await load();
  const gaps = {
    ...all,
    features: all.features.filter((f) => f.properties.kind !== "pass" || !source || !f.properties.served_by?.includes(source)),
  };
  if (kind.kind === "marc" && kind.resolutionM <= 1000) {
    return source ? findUnresolvedPass(lat, lon, source, gaps) : null;
  }
  const hit = findTidalGap(lat, lon, gaps, UNRESOLVED_RADIUS_KM);
  return hit?.kind === "pass" ? hit : null;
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
