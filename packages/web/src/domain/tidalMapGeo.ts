// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

/**
 * Geometry and classification behind the tidal-sources map of /methodologie.
 *
 * Pure functions, no Leaflet: the map component feeds them GeoJSON it
 * fetched and the answer the API gave for a click, and renders what comes
 * back. The class boundaries mirror the server's confidence rule
 * (``narrow_pass.confidence_for_point``): an atlas at 1 km or finer resolves
 * a race or an estuary mouth and is tagged high; coarser only says "there is
 * tide here".
 */
import type { Feature, FeatureCollection, Geometry, MultiPolygon, Point, Polygon } from "geojson";

export type PrecisionClass = "fine" | "medium" | "coarse" | "global";

const FINE_MAX_M = 500;
const MEDIUM_MAX_M = 1000;
const COARSE_MAX_M = 3000;

/** Precision class of an atlas from its grid size in metres; ``null`` is SMOC. */
export function precisionClass(resolutionM: number | null | undefined): PrecisionClass {
  if (resolutionM == null || resolutionM > COARSE_MAX_M) return "global";
  if (resolutionM <= FINE_MAX_M) return "fine";
  if (resolutionM <= MEDIUM_MAX_M) return "medium";
  return "coarse";
}

/**
 * What the API answered for a point, reduced to what the popup says.
 * ``source`` is the runtime label (``marc_finis_250m``, ``shom_c2d_558_morbihan``,
 * ``openmeteo_smoc``); ``covered: false`` and an absent label both mean SMOC.
 */
export interface SourceAnswer {
  kind: "shom" | "atlas" | "smoc" | "land" | "unknown";
  label: string;
  precision: PrecisionClass;
  resolutionM: number | null;
  shomDistanceM: number | null;
  /** For ``unknown``: the documented zone and why its current is withheld. */
  unknown?: { zone: string; reason: "managed" | "unresolved" | "non_tidal" | "model_edge" };
}

export function classifyAnswer(overlay: {
  covered?: boolean;
  land?: boolean;
  unknown?: { zone: string | null; reason: string };
  current_source?: string;
  atlas_resolution_m?: number | null;
  shom_nearest_km?: number | null;
}): SourceAnswer {
  if (overlay.land) {
    return { kind: "land", label: "land", precision: "global", resolutionM: null, shomDistanceM: null };
  }
  // A documented zone (the Rance above its tidal power plant): the server
  // withholds the current, it does not fall back to SMOC, and the card must
  // not say it does.
  if (overlay.unknown) {
    const r = overlay.unknown.reason;
    const reason = r === "unresolved" || r === "non_tidal" || r === "model_edge" ? r : "managed";
    return {
      kind: "unknown",
      label: "unknown",
      precision: "global",
      resolutionM: null,
      shomDistanceM: null,
      unknown: { zone: overlay.unknown.zone ?? "", reason },
    };
  }
  const label = overlay.covered && overlay.current_source ? overlay.current_source : "openmeteo_smoc";
  if (label.startsWith("shom_c2d_")) {
    const km = overlay.shom_nearest_km ?? null;
    return {
      kind: "shom",
      label,
      precision: "fine",
      resolutionM: null,
      shomDistanceM: km == null ? null : Math.round((km * 1000) / 10) * 10,
    };
  }
  if (label === "openmeteo_smoc") {
    return { kind: "smoc", label, precision: "global", resolutionM: null, shomDistanceM: null };
  }
  const fromLabel = /_(\d+)m$/.exec(label);
  const res = overlay.atlas_resolution_m ?? (fromLabel ? Number(fromLabel[1]) : null);
  return { kind: "atlas", label, precision: precisionClass(res), resolutionM: res, shomDistanceM: null };
}

/** Flat-earth distance in kilometres, good to a few metres over a few degrees. */
export function kmBetween(lat1: number, lon1: number, lat2: number, lon2: number): number {
  const dLat = (lat2 - lat1) * 111;
  const dLon = (lon2 - lon1) * 111 * Math.cos(((lat1 + lat2) / 2) * (Math.PI / 180));
  return Math.hypot(dLat, dLon);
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
  if (!inRing(x, y, coords[0])) return false;
  for (let k = 1; k < coords.length; k++) if (inRing(x, y, coords[k])) return false;
  return true;
}

/** Ray casting on a GeoJSON Polygon or MultiPolygon, holes honoured. */
export function pointInGeometry(lon: number, lat: number, geometry: Geometry | null | undefined): boolean {
  if (!geometry) return false;
  if (geometry.type === "Polygon") return inPolygon(lon, lat, (geometry as Polygon).coordinates);
  if (geometry.type === "MultiPolygon") {
    return (geometry as MultiPolygon).coordinates.some((c) => inPolygon(lon, lat, c));
  }
  return false;
}

/**
 * A source whose extent spans more than half the globe (FES, TPXO): the
 * fallback tier of the cascade, never a candidate that could cover a zone.
 */
export function isGlobalExtent(geometry: Geometry | null | undefined): boolean {
  if (!geometry || (geometry.type !== "Polygon" && geometry.type !== "MultiPolygon")) return false;
  let min = Infinity;
  let max = -Infinity;
  const rings = geometry.type === "Polygon" ? [geometry.coordinates] : geometry.coordinates;
  for (const poly of rings) {
    for (const [lon] of poly[0]) {
      if (lon < min) min = lon;
      if (lon > max) max = lon;
    }
  }
  return max - min > 180;
}

export type CurrentBand = "over15" | "over05" | "under05" | "unknown";

/**
 * The computed "where the current matters" band at a point. The 1.5 kt and
 * 0.5 kt masks come from the MARC ATLNE atlas (North-East Atlantic) and,
 * when built, from FES2014 for the whole world: with a worldwide mask
 * loaded (a feature flagged ``global``), a point outside both bands is
 * calm; with ATLNE alone, outside its footprint the answer is ``unknown``.
 */
export function currentBand(
  lon: number,
  lat: number,
  masks: FeatureCollection<Geometry, { threshold_kt: number; global?: boolean }> | null,
  atlneFootprint: Geometry | null,
): CurrentBand {
  if (!masks) return "unknown";
  const over15 = masks.features.some(
    (f) => f.properties.threshold_kt >= 1.5 && pointInGeometry(lon, lat, f.geometry),
  );
  if (over15) return "over15";
  const over05 = masks.features.some(
    (f) => f.properties.threshold_kt < 1.5 && pointInGeometry(lon, lat, f.geometry),
  );
  if (over05) return "over05";
  if (masks.features.some((f) => f.properties.global)) return "under05";
  return atlneFootprint && pointInGeometry(lon, lat, atlneFootprint) ? "under05" : "unknown";
}

/**
 * The four colours of the map, computed by ``build_tidal_world_map.py`` for
 * the 1.5 kt areas and for each known pass: served by a tidal source,
 * not served but an open source exists, not served and the known data is
 * closed or unclear, not served and nothing is known.
 */
export type ZoneStatus = "calm" | "covered" | "target" | "blocked" | "unknown";
/** Legend order; ``calm`` is covered water under 0.5 kt, drawn pale. */
export const ZONE_STATUSES: readonly ZoneStatus[] = ["covered", "calm", "target", "blocked", "unknown"];

export interface ZoneProperties {
  status: ZoneStatus;
  /** Lower bound of the green band, in knots, on ``covered`` features only. */
  min_kt?: number;
}

/** The zone under a point: its status and, for covered water, its band. */
export function statusAt(
  lon: number,
  lat: number,
  status: FeatureCollection<Geometry, ZoneProperties> | null,
): ZoneProperties | null {
  if (!status) return null;
  const hit = status.features.find((f) => pointInGeometry(lon, lat, f.geometry));
  return hit ? hit.properties : null;
}

export interface PassProperties {
  name: string;
  status: ZoneStatus;
  country: string;
  max_spring_kt: number | null;
  max_spring_text: string | null;
  confidence: string;
  source_url: string | null;
  coverage_class: PrecisionClass;
  best_source: string | null;
  candidates: string[];
  in_objective: boolean;
  /** Set by the map builder where the app serves a value at the pass, but one
      under 60 % of the published current: neither covered nor without a
      source. ``ratio`` is what ``source`` holds of it. */
  underestimated?: { source: string; ratio: number };
}

/** The engine's own radius for "this leg passes a known race"
    (``tidal_gaps.tidal_gap_at(pass_radius_km)``), so the card and the
    warning name the same pass for the same point. */
const PASS_RADIUS_KM = 15;

/** The known pass nearest to a point within ``maxKm``, or ``null``. */
export function nearestPass(
  lat: number,
  lon: number,
  passes: FeatureCollection<Point, PassProperties> | null,
  maxKm = PASS_RADIUS_KM,
): { feature: Feature<Point, PassProperties>; km: number } | null {
  if (!passes) return null;
  let best: { feature: Feature<Point, PassProperties>; km: number } | null = null;
  for (const f of passes.features) {
    const [plon, plat] = f.geometry.coordinates;
    const km = kmBetween(lat, lon, plat, plon);
    if (km <= maxKm && (!best || km < best.km)) best = { feature: f, km };
  }
  return best;
}

/** What a registry source is at a point, for the card's one-line list:
    the one the app uses, the global fallback, an integrated source passed
    over here, or one not integrated and why (licence compatible, to
    clarify, blocked). */
export type SourceRole = "used" | "fallback" | "passed" | "ok" | "clarify" | "blocked";

/** The registry id of the worldwide general current, the cascade's last tier. */
export const SMOC_SOURCE_ID = "cmems_global_smoc";

const ROLE_ORDER: readonly SourceRole[] = ["used", "fallback", "passed", "ok", "clarify", "blocked"];

/** The registry sources that matter at a point, with their role there: the
    used one first, then the integrated ones, then the missing ones, finest
    grid first within each. ``live`` is the registry status as the server
    confirms it (``current`` for a source it serves). Registry extents are
    rough boxes, so two rules keep the list to what bears on the point:

    - ``heldBy``, the atlases the server says hold the point (passed over
      for a finer one, a weak tide): an integrated source is listed only if
      one of its atlases is there. ``null`` when the server could not say,
      then the extent alone decides.
    - ``usedResolutionM``, the grid of the source in use: a missing source
      is listed only if it would do better, a finer grid, or tables and
      stations where the grid in use is coarser than 1 km.

    A source without currents or hidden from the registry table is left out. */
export function sourcesAt<
  P extends { id: string; status: string; resolution_m: number | null; hide_in_table?: boolean; atlases?: string[] },
>(
  lat: number,
  lon: number,
  features: readonly Feature<Geometry, P>[],
  live: (p: P) => string,
  usedId: string | null,
  opts: { heldBy?: ReadonlySet<string> | null; usedResolutionM?: number | null } = {},
): { source: P; role: SourceRole }[] {
  const usedRes = opts.usedResolutionM ?? null;
  const improves = (p: P) =>
    usedRes == null || (p.resolution_m == null ? usedRes > 1000 : p.resolution_m < usedRes);
  const out: { source: P; role: SourceRole }[] = [];
  for (const f of features) {
    const p = f.properties;
    if (p.hide_in_table || !pointInGeometry(lon, lat, f.geometry)) continue;
    const status = live(p);
    let role: SourceRole | null = null;
    if (p.id === usedId) role = "used";
    else if (status === "current") {
      if (p.id === SMOC_SOURCE_ID) role = "fallback";
      else if (!opts.heldBy || p.atlases?.some((a) => opts.heldBy?.has(a))) role = "passed";
    } else if ((status === "ok" || status === "clarify" || status === "blocked") && improves(p)) role = status;
    if (role) out.push({ source: p, role });
  }
  const res = (p: P) => p.resolution_m ?? Number.POSITIVE_INFINITY;
  return out.sort((a, b) => ROLE_ORDER.indexOf(a.role) - ROLE_ORDER.indexOf(b.role) || res(a.source) - res(b.source));
}

/** HTML-escape for popup strings built from data files. */
export function esc(value: unknown): string {
  return String(value ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c] ?? c);
}

/** One atlas (or SHOM zone) as the server's coverage endpoint lists it. */
export interface CoverageAtlas {
  name: string;
  source?: string;
  /** The ``current_source`` label the overlay answers with when this atlas wins. */
  label?: string;
  rank?: number;
  resolution_m?: number;
  confidence?: string;
  /** When the atlas was built, ISO; absent on frozen editions. */
  built_at?: string | null;
  /** Last instant its harmonic analysis covered, ISO. */
  record_end?: string | null;
  /** ``[lat_min, lon_min, lat_max, lon_max]``. */
  bbox: [number, number, number, number];
  /** Tiles holding at least one cell, same layout as ``bbox``. */
  cells: [number, number, number, number][];
}

const inBox = (lat: number, lon: number, b: [number, number, number, number]) =>
  lat >= b[0] && lat <= b[2] && lon >= b[1] && lon <= b[3];

/**
 * The served atlases whose extent holds a point, in the order the cascade
 * tries them: SHOM zones first (they win within 500 m of a surveyed point),
 * then rank, then resolution. ``describe`` gives an atlas its rank and
 * resolution (from the rasters manifest); an atlas it does not know goes
 * last among its rank. The first entry is what the server should answer,
 * the others are covering the point too and were passed over.
 */
export function cascadeAt(
  lat: number,
  lon: number,
  atlases: CoverageAtlas[],
  describe: (name: string) => { rank: number; resolution_m: number } | null,
): CoverageAtlas[] {
  const here = atlases.filter((a) => inBox(lat, lon, a.bbox) && a.cells.some((c) => inBox(lat, lon, c)));
  const key = (a: CoverageAtlas) => {
    if (a.source === "shom") return [-1, 0, 0] as const;
    const d = a.rank != null && a.resolution_m != null ? { rank: a.rank, resolution_m: a.resolution_m } : describe(a.name);
    return d ? ([0, -d.rank, d.resolution_m] as const) : ([0, 0, 1e9] as const);
  };
  return here.sort((a, b) => {
    const ka = key(a);
    const kb = key(b);
    return ka[0] - kb[0] || ka[1] - kb[1] || ka[2] - kb[2] || a.name.localeCompare(b.name);
  });
}

/** Whether a server label (``marc_finis_250m``, ``shom_c2d_558_morbihan``)
    names this coverage entry. */
export function labelNamesAtlas(label: string, atlas: CoverageAtlas): boolean {
  if (atlas.label) return atlas.label === label;
  return label.toUpperCase().includes(atlas.name.toUpperCase());
}
