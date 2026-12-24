// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import type {
  MarineHourly,
} from "../types";
import { API_BASE } from "./config";
import { GLOBAL_CURRENT_SOURCE, underestimatedPassAt } from "../domain/tidalGaps";
import { readConfidence } from "../domain/currentConfidence";
import { fromOverlay, unknownCurrentAt, unknownZoneAt, withhold, type OverlayUnknown, type UnknownCurrent } from "../domain/unknownCurrent";
import { ATLAS_CORRIDOR_TIMEOUT_MS, CORRIDOR_TIMEOUT_MS, SPOT_TIMEOUT_MS } from "./deadline";
import { noteIfRefused } from "./openMeteoQuota";
import { storeBounded } from "./boundedCache";
import { LOCAL_STORAGE_KEYS } from "../storage/keys";
import { parisIsoToUtcMs, utcMsToParisIso } from "../domain/datetime";
import {
  CURRENT_RELEVANCE_THRESHOLD_KN,
  TIDE_RANGE_RELEVANCE_THRESHOLD_M,
} from "../domain/thresholds";

const MARINE_URL = "https://marine-api.open-meteo.com/v1/marine";

// 8 vars on Marine endpoint (waves x5 + currents x2 + tide x1) — under the
// 10-var-per-call cap. Mirrors packages/data-adapters/.../openmeteo.py:_MARINE_VARS.
const MARINE_VARS =
  "wave_height,wave_period,wave_direction,wind_wave_height,swell_wave_height," +
  "ocean_current_velocity,ocean_current_direction,sea_level_height_msl";

// Open-Meteo Marine returns ocean_current_velocity in km/h by default.
// 1 nautical mile = 1852 m → 1 kn = 1.852 km/h.
const KMH_TO_KN = 1 / 1.852;

// Open-Meteo declares the grid of its Météo-France marine models (currents, sea
// level and waves alike) half a cell too far north and east: the nodes are on
// multiples of 1/12°, it puts them 1/24° further. For three points in
// four the cell it picks is then not the nearest, up to 10 km off, 2 kt of
// difference near Ushant. Asking half a cell further north-east gives the nearest one. No value
// is changed: this only chooses the cell. Mirrors MARINE_GRID_SHIFT_DEG in
// packages/data-adapters/.../openmeteo.py (open-meteo/open-meteo, issue 2494).
//
// The day the grid is corrected, the answers show it (`marineGridShift`) and
// the shift stops by itself. Both can then go.
const MARINE_GRID_SHIFT_DEG = 1 / 24;
let gridShift = MARINE_GRID_SHIFT_DEG;

// MARC PREVIMER overlay served by our HF Space wrapper. Returns hourly tide
// + current resampled from harmonic constants when the spot lies inside one
// of the 7 published atlases (ATLNE, MANGA, FINIS, MANW, MANE, SUDBZH, AQUI).
// The current it gives is the whole one: the tide of the best source, plus a
// share of the general circulation and of the wave drift. Outside coverage the
// response carries ``covered: false`` and we keep the Open-Meteo SMOC values.
const MARC_URL = `${API_BASE}/api/v1/marine/marc`;

const cache = new Map<string, { data: MarineHourly; fetchedAt: number }>();
const CACHE_TTL = 30 * 60 * 1000;
/** A point the atlases failed to answer is asked again soon: keeping it for
    half an hour would keep the coarse current long after they came back. */
const UNREACHABLE_TTL = 60 * 1000;
// Shared by the spot page and the route corridors (see `fetchMarineCorridor`),
// 16 to 28 KiB an entry: room for the spots of a session and a dozen
// corridors, a few megabytes at most.
const MARINE_CACHE_MAX = 300;

interface RawPoint {
  latitude?: number | null;
  longitude?: number | null;
  hourly?: RawHourly;
}

interface RawHourly {
  time?: string[];
  wave_height?: (number | null)[];
  wave_period?: (number | null)[];
  wave_direction?: (number | null)[];
  ocean_current_velocity?: (number | null)[];
  ocean_current_direction?: (number | null)[];
  sea_level_height_msl?: (number | null)[];
}

export interface MarcOverlay {
  covered: boolean;
  // Client side only: the server was asked and did not answer. Not the same
  // as "not covered", where the global model is the right answer.
  unreachable?: true;
  // More than about 2 km inland: the server answers nothing rather than an
  // atlas cell found within its 5 km search radius.
  land?: boolean;
  current_source?: string;
  atlas_resolution_m?: number | null;
  // Revision of the atlas set. Absent on a server that predates it.
  atlas_version?: string | null;
  z0_hydro_m?: number | null;
  times?: string[];
  tide_height_m?: (number | null)[];
  current_speed_kn?: (number | null)[];
  current_direction_to_deg?: (number | null)[];
  // Set when the server withholds the current at this point: a documented
  // zone, or dead water of a coastal atlas (``reason: "model_edge"``, no zone).
  // ``fields`` may name the height alone: the current then stands.
  unknown?: OverlayUnknown;
  // How far the current here can be trusted (``domain/currentConfidence``).
  // Sent whether or not an atlas covers the point: the global model is
  // assessed too, and answers where ``covered`` is false.
  confidence?: unknown;
  // National tidal coefficient at the start of the requested window
  // (Brest-anchored, integer in [20, 120]). Surfaced by the server when
  // the SHOM registry has Brest constants loaded; null otherwise.
  tide_coefficient?: number | null;
}

function pad(arr: (number | null)[] | undefined, n: number): (number | null)[] {
  const out: (number | null)[] = new Array(n).fill(null);
  if (!arr) return out;
  for (let i = 0; i < Math.min(arr.length, n); i++) out[i] = arr[i] ?? null;
  return out;
}

const UNREACHABLE: MarcOverlay = { covered: false, unreachable: true };

async function fetchMarcOverlay(
  lat: number,
  lon: number,
  startUtcIso: string,
  endUtcIso: string,
  timeoutMs: number = SPOT_TIMEOUT_MS,
): Promise<MarcOverlay> {
  const url =
    `${MARC_URL}?lat=${lat}&lon=${lon}` +
    `&start=${encodeURIComponent(startUtcIso)}` +
    `&end=${encodeURIComponent(endUtcIso)}` +
    `&step_minutes=60`;
  try {
    const resp = await fetch(url, { signal: AbortSignal.timeout(timeoutMs) });
    if (!resp.ok) return UNREACHABLE;
    return (await resp.json()) as MarcOverlay;
  } catch {
    return UNREACHABLE;
  }
}

// ── MARC coverage ────────────────────────────────────────────────────────────
//
// `/api/v1/marine/marc` answers 200 with `covered: false` outside the atlases,
// which is the right contract for one point and the wrong cost for a route: a
// Mediterranean plan measured 14 uncovered answers out of 14 calls, one per
// corridor point, none of which could ever have carried data. The Space now
// publishes the bounding boxes so a client can decide not to ask.
//
// The promise is one-directional, and the server says so: outside every box
// there is nothing to fetch, inside one there may still be nothing (the SHOM
// boxes wrap a scattered point cloud with land and gaps in it). Skipping
// outside them loses no data; assuming coverage inside them would be wrong,
// which is why the overlay is still fetched and still merged only when it
// reports `covered`.
//
// A bounding box alone is too coarse to be useful everywhere: MARC's ATLNE
// spans [39.98, -20.03] to [64.99, 15.00], which swallows the whole western
// Mediterranean while holding no data there. Entries therefore also carry
// `cells`, the exact union of their non-empty tiles, and that is what a point
// is tested against when it is present.

/** [lat_min, lon_min, lat_max, lon_max] in degrees WGS84, latitude first. */
type CoverageRect = [number, number, number, number];

export interface MarcAtlasBox {
  name: string;
  source: string;
  bbox: CoverageRect;
  /** Non-empty tiles of this atlas. When present and non-empty it is what
      decides, the bbox merely wrapping it. Absent on a Space that predates
      the field, and the bbox then decides on its own. */
  cells?: CoverageRect[];
}

const COVERAGE_URL = `${MARC_URL}/coverage`;
const COVERAGE_STORAGE_KEY = LOCAL_STORAGE_KEYS.marcCoverage;
/** The server sends `max-age=86400` on a real answer. Mirrored here so a
    reload does not re-ask, and so the HTTP cache is not the only line of
    defence (Chrome on Android evicts it under pressure). */
const COVERAGE_TTL_MS = 24 * 3600 * 1000;
/** An empty list is what a Space that booted without the atlas dataset
    reports, and the server caches that answer for 5 minutes only. Persisting
    it for a day would tell a client to skip the atlases long after they came
    back. */
const COVERAGE_EMPTY_TTL_MS = 5 * 60 * 1000;

/** Four finite numbers, latitude first, mins before maxes. */
function toRect(value: unknown): CoverageRect | null {
  if (!Array.isArray(value) || value.length !== 4) return null;
  if (!value.every((v) => typeof v === "number" && Number.isFinite(v))) return null;
  const [latMin, lonMin, latMax, lonMax] = value as CoverageRect;
  if (latMin > latMax || lonMin > lonMax) return null;
  return [latMin, lonMin, latMax, lonMax];
}

function inRect(lat: number, lon: number, [latMin, lonMin, latMax, lonMax]: CoverageRect): boolean {
  return lat >= latMin && lat <= latMax && lon >= lonMin && lon <= lonMax;
}

/**
 * Shape check on the coverage payload. Returns `null` for anything that is
 * not the documented body, which the callers read as "unknown coverage" and
 * therefore as "ask MARC, like before".
 *
 * An entry that does not parse is dropped rather than taken as grounds to
 * reject the whole answer: one atlas the client cannot read is no reason to
 * spend a request on every point of every other. Dropping it can only make
 * the client ask more often, never less.
 */
export function parseMarcCoverage(body: unknown): MarcAtlasBox[] | null {
  if (typeof body !== "object" || body === null) return null;
  const atlases = (body as { atlases?: unknown }).atlases;
  if (!Array.isArray(atlases)) return null;
  const out: MarcAtlasBox[] = [];
  for (const entry of atlases) {
    if (typeof entry !== "object" || entry === null) continue;
    const { name, source, bbox, cells } = entry as Record<string, unknown>;
    if (typeof name !== "string" || typeof source !== "string") continue;
    const box = toRect(bbox);
    if (!box) continue;
    const parsed: MarcAtlasBox = { name, source, bbox: box };
    if (Array.isArray(cells)) {
      const rects = cells.map(toRect).filter((r): r is CoverageRect => r !== null);
      // A `cells` list that survives validation is what decides. One that does
      // not (empty, or nothing readable in it) leaves the bbox in charge,
      // which is the coarser and safer of the two answers.
      if (rects.length > 0) parsed.cells = rects;
    }
    out.push(parsed);
  }
  return out;
}

/**
 * Whether the atlases could have anything to say at this point.
 *
 * `null` means we do not know (endpoint missing, offline, malformed body):
 * the answer is then "ask", which is exactly the behaviour that shipped
 * before this existed.
 */
export function marcMayCover(lat: number, lon: number, atlases: MarcAtlasBox[] | null): boolean {
  if (atlases === null) return true;
  return atlases.some((atlas) =>
    atlas.cells && atlas.cells.length > 0
      ? atlas.cells.some((cell) => inRect(lat, lon, cell))
      : inRect(lat, lon, atlas.bbox),
  );
}

function readStoredCoverage(now: number): MarcAtlasBox[] | null {
  try {
    const raw = localStorage.getItem(COVERAGE_STORAGE_KEY);
    if (!raw) return null;
    const stored = JSON.parse(raw) as { fetchedAt?: unknown; atlases?: unknown };
    if (typeof stored.fetchedAt !== "number") return null;
    const atlases = parseMarcCoverage(stored);
    if (!atlases) return null;
    const ttl = atlases.length > 0 ? COVERAGE_TTL_MS : COVERAGE_EMPTY_TTL_MS;
    return now - stored.fetchedAt < ttl ? atlases : null;
  } catch {
    return null;
  }
}

function storeCoverage(atlases: MarcAtlasBox[]): void {
  try {
    localStorage.setItem(
      COVERAGE_STORAGE_KEY,
      JSON.stringify({ fetchedAt: Date.now(), atlases }),
    );
  } catch {
    // Storage full or disabled. The session cache still saves the repeats.
  }
}

/** Short: without the boxes every point is simply asked about. */
const COVERAGE_TIMEOUT_MS = 8000;

let coverageInFlight: Promise<MarcAtlasBox[] | null> | undefined;

/**
 * The atlas bounding boxes, once per session.
 *
 * Resolves to `null` when the endpoint is missing or unreadable, which is not
 * an error: a Space that predates the route answers 404, and every caller then
 * falls back to asking MARC per point. Memoised either way so a deploy lag
 * costs one request, not one per corridor point.
 */
function fetchMarcCoverage(): Promise<MarcAtlasBox[] | null> {
  if (coverageInFlight) return coverageInFlight;
  coverageInFlight = (async () => {
    const stored = readStoredCoverage(Date.now());
    if (stored) return stored;
    try {
      const resp = await fetch(COVERAGE_URL, { signal: AbortSignal.timeout(COVERAGE_TIMEOUT_MS) });
      if (!resp.ok) return null;
      const atlases = parseMarcCoverage(await resp.json());
      if (!atlases) return null;
      storeCoverage(atlases);
      return atlases;
    } catch {
      // No answer at all says nothing about the route: asked again next time.
      coverageInFlight = undefined;
      return null;
    }
  })();
  return coverageInFlight;
}

/** Test seam: forget the session's coverage answer. Not used by the app. */
export function clearMarcCoverageCache(): void {
  coverageInFlight = undefined;
}

/** How long a spot outside every atlas waits for the server. What it can
    bring there is the confidence in the global model, never a value: the
    forecast is not held back for it. */
const UNCOVERED_TIMEOUT_MS = 2500;

/** The overlay for one spot. Outside every atlas the server is still asked,
    briefly: it is the one to say how far the global model can be trusted, and
    no answer there is no loss of atlas to report. */
async function fetchSpotOverlay(
  lat: number,
  lon: number,
  startUtcIso: string,
  endUtcIso: string,
  atlases: MarcAtlasBox[] | null,
): Promise<MarcOverlay | null> {
  if (marcMayCover(lat, lon, atlases)) return fetchMarcOverlay(lat, lon, startUtcIso, endUtcIso);
  const answer = await fetchMarcOverlay(lat, lon, startUtcIso, endUtcIso, UNCOVERED_TIMEOUT_MS);
  return answer.unreachable ? null : answer;
}

// ── MARC overlays for a whole corridor ───────────────────────────────────────
//
// Coverage (#322) removed the calls that could never have carried data. What
// remains is an Atlantic route, where every corridor point *is* covered and
// each one was still a round trip of its own: fifteen requests, fifteen
// harmonic evaluations, fifteen rate-limit hits, for one route. The Space now
// takes the whole corridor in one POST and answers in the same order, one
// element per point, each element exactly the per-point GET's body. Same
// rate-limit bucket, one hit.
//
// Availability is discovered rather than configured: a deployment that
// predates the route answers 404 or 405, and the client falls back to the
// per-point path and remembers for the page load. Every other failure is
// treated as "no overlay", which is what a failed per-point GET already did:
// the corridor keeps its Open-Meteo SMOC values rather than losing its marine
// data altogether, and each point says its atlases were out of reach.

const MARC_BATCH_URL = `${MARC_URL}/batch`;

/** Server cap. A corridor is far under it; chunking is belt and braces. */
const MARC_BATCH_MAX_POINTS = 120;

/** `null` while nothing is known, then the verdict for this page load. */
let marcBatchAvailable: boolean | null = null;

/** Test seam: the verdict is a page-load fact, and tests need several. */
export function resetMarcBatchSupport(): void {
  marcBatchAvailable = null;
}

/**
 * One POST for up to `MARC_BATCH_MAX_POINTS` points.
 *
 * Returns `null` when the route is absent, so the caller can fall back;
 * returns ``UNREACHABLE`` for every point when the route is there but the call
 * failed, which is the per-point behaviour on a failed GET.
 */
async function fetchMarcOverlayBatch(
  points: { lat: number; lon: number }[],
  startUtcIso: string,
  endUtcIso: string,
): Promise<(MarcOverlay | null)[] | null> {
  let resp: Response;
  try {
    resp = await fetch(MARC_BATCH_URL, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        points: points.map((p) => [p.lat, p.lon]),
        start: startUtcIso,
        end: endUtcIso,
        step_minutes: 60,
      }),
      signal: AbortSignal.timeout(ATLAS_CORRIDOR_TIMEOUT_MS),
    });
  } catch {
    // Transport failure. Not a verdict on the route: the next corridor may
    // well succeed, so the availability flag is left alone.
    return points.map(() => UNREACHABLE);
  }
  if (resp.status === 404 || resp.status === 405) return null;
  if (!resp.ok) return points.map(() => UNREACHABLE);
  let body: unknown;
  try {
    body = await resp.json();
  } catch {
    return points.map(() => UNREACHABLE);
  }
  const overlays = (body as { overlays?: unknown })?.overlays;
  // A length mismatch would silently attach one point's tide to another's
  // position, so it is rejected whole.
  if (!Array.isArray(overlays) || overlays.length !== points.length) {
    return points.map(() => UNREACHABLE);
  }
  return overlays.map((o) =>
    o && typeof o === "object" ? (o as MarcOverlay) : null,
  );
}

/**
 * Overlays for a corridor, aligned with `points`, `null` where none applies.
 *
 * Points the atlases cannot cover never leave the browser. When none is
 * covered, nothing is requested at all.
 */
async function fetchMarcOverlays(
  points: { lat: number; lon: number }[],
  startUtcIso: string,
  endUtcIso: string,
  atlases: MarcAtlasBox[] | null,
): Promise<(MarcOverlay | null)[]> {
  const out: (MarcOverlay | null)[] = points.map(() => null);
  const covered: number[] = [];
  for (let i = 0; i < points.length; i++) {
    if (marcMayCover(points[i].lat, points[i].lon, atlases)) covered.push(i);
  }
  if (covered.length === 0) return out;

  if (marcBatchAvailable !== false) {
    const chunks: number[][] = [];
    for (let i = 0; i < covered.length; i += MARC_BATCH_MAX_POINTS) {
      chunks.push(covered.slice(i, i + MARC_BATCH_MAX_POINTS));
    }
    const answers = await Promise.all(
      chunks.map((chunk) =>
        fetchMarcOverlayBatch(chunk.map((i) => points[i]), startUtcIso, endUtcIso),
      ),
    );
    if (answers.every((a) => a !== null)) {
      marcBatchAvailable = true;
      chunks.forEach((chunk, c) => {
        chunk.forEach((i, k) => {
          out[i] = answers[c]![k];
        });
      });
      return out;
    }
    marcBatchAvailable = false;
  }

  const perPoint = await Promise.all(
    covered.map((i) => fetchMarcOverlay(points[i].lat, points[i].lon, startUtcIso, endUtcIso, ATLAS_CORRIDOR_TIMEOUT_MS)),
  );
  covered.forEach((i, k) => {
    out[i] = perPoint[k];
  });
  return out;
}

/** What the server says about the current, beside its values: carried whether
    or not an atlas answered. */
function withServerJudgement(data: MarineHourly, overlay: MarcOverlay | null): MarineHourly {
  const confidence = readConfidence(overlay?.confidence);
  const version = overlay?.atlas_version;
  if (!confidence && !version) return data;
  return { ...data, ...(confidence ? { confidence } : {}), ...(version ? { atlas_version: version } : {}) };
}

/** What the server withholds at a point, with the source it withholds: named
    apart when it is, else the one of the answer itself. */
function toldUnknown(overlay: MarcOverlay | null): UnknownCurrent | null {
  if (!overlay?.unknown) return null;
  return fromOverlay({ ...overlay.unknown, source: overlay.unknown.source ?? overlay.current_source });
}

// Merge the atlas overlay into the OM-shaped MarineHourly, index by index.
// The current and the height are two separate answers: only the MARC atlases
// carry both, BSH and the Copernicus ones hold the current alone. Each series
// the overlay brings overrides the global model on matching hours, the other
// keeps it. ``tide_height_zh_m`` (chart datum, what nautical charts and SHOM
// annuals display) exists only when the overlay has a height and its datum.
export function mergeMarcOverlay(
  base: MarineHourly,
  overlay: MarcOverlay | null,
): MarineHourly {
  if (overlay?.unreachable) return { ...base, atlas_unreachable: true };
  const data = withServerJudgement(base, overlay);
  if (!overlay || !overlay.covered || !overlay.times) return data;
  const heights = overlay.tide_height_m;
  const speeds = overlay.current_speed_kn;
  const directions = overlay.current_direction_to_deg;
  const hasCurrent = speeds != null && directions != null;
  if (!heights && !hasCurrent) return data;
  const marcIdxByMinuteMs = new Map<number, number>();
  for (let i = 0; i < overlay.times.length; i++) {
    const ms = Date.parse(overlay.times[i]);
    if (Number.isFinite(ms)) {
      marcIdxByMinuteMs.set(Math.floor(ms / 60000) * 60000, i);
    }
  }

  const n = data.time.length;
  const tideMsl = data.tide_height_m.slice();
  const z0 = overlay.z0_hydro_m;
  const tideZh: (number | null)[] | undefined =
    heights && z0 != null ? new Array(n).fill(null) : undefined;
  const speed = data.current_speed_kn.slice();
  const dirTo = data.current_direction_to_deg.slice();

  for (let i = 0; i < n; i++) {
    const utcMs = parisIsoToUtcMs(data.time[i]);
    const key = Math.floor(utcMs / 60000) * 60000;
    const j = marcIdxByMinuteMs.get(key);
    if (j == null) continue;
    const tm = heights?.[j];
    if (tm != null) {
      tideMsl[i] = tm;
      if (tideZh && z0 != null) tideZh[i] = tm - z0;
    }
    if (hasCurrent) {
      const sp = speeds[j];
      const dr = directions[j];
      if (sp != null) speed[i] = sp;
      if (dr != null) dirTo[i] = dr;
    }
  }

  return {
    ...data,
    tide_height_m: tideMsl,
    ...(tideZh ? { tide_height_zh_m: tideZh, z0_hydro_m: z0! } : {}),
    current_speed_kn: speed,
    current_direction_to_deg: dirTo,
    // The label names the source of the current: without one from the overlay,
    // the numbers on screen are still the global model's.
    ...(hasCurrent
      ? {
          current_source: overlay.current_source,
          marc_resolution_m: overlay.atlas_resolution_m ?? undefined,
          ...(overlay.atlas_version ? { atlas_version: overlay.atlas_version } : {}),
        }
      : {}),
    tide_coefficient: overlay.tide_coefficient ?? null,
  };
}

// 7-day UTC window anchored at "today 00:00 Europe/Paris" — matches the OM
// forecast horizon so MARC and SMOC align hour-for-hour after merge.
function marcWindow(): [string, string] {
  const now = new Date();
  const dayParis = new Intl.DateTimeFormat("en-CA", {
    timeZone: "Europe/Paris",
    year: "numeric", month: "2-digit", day: "2-digit",
  }).format(now);
  const startMs = parisIsoToUtcMs(`${dayParis}T00:00`);
  const endMs = startMs + 7 * 24 * 3600 * 1000;
  return [new Date(startMs).toISOString(), new Date(endMs).toISOString()];
}

function isFresh(entry: { data: MarineHourly; fetchedAt: number }, now: number): boolean {
  return now - entry.fetchedAt < (entry.data.atlas_unreachable ? UNREACHABLE_TTL : CACHE_TTL);
}

/** Cache key. 4 decimals is ~11 m: two points closer than that would have
    returned the same forecast anyway. Shared by the single-point and the
    corridor paths so one fills the other's cache. */
function marineCacheKey(lat: number, lon: number): string {
  return `${lat.toFixed(4)},${lon.toFixed(4)}`;
}

/** Open-Meteo's hourly block, reshaped into our units and null-padded. */
function toMarineHourly(raw: RawPoint | null): MarineHourly | null {
  const h = raw?.hourly;
  if (!h || !h.time) return null;
  const n = h.time.length;
  return {
    time: h.time,
    wave_height_m: pad(h.wave_height, n),
    wave_period_s: pad(h.wave_period, n),
    wave_direction_deg: pad(h.wave_direction, n),
    current_speed_kn: pad(h.ocean_current_velocity, n).map((v) =>
      v == null ? null : v * KMH_TO_KN
    ),
    current_direction_to_deg: pad(h.ocean_current_direction, n),
    tide_height_m: pad(h.sea_level_height_msl, n),
  };
}

const MARINE_QUERY = `hourly=${MARINE_VARS}&timezone=Europe/Paris&forecast_days=7`;

/**
 * How far off the grid of an answer is, `null` when it does not say.
 *
 * Each element names the cell it was read at: on a multiple of 1/12° when the
 * grid is right, half a cell further when it is not. A multiple of 0.25° proves
 * nothing: it may come from the ECMWF wave model that stands in when the
 * Météo-France one is late.
 */
function marineGridShift(answer: (RawPoint | null)[]): number | null {
  for (const el of answer) {
    if (el?.latitude == null || el.longitude == null) continue;
    const cells = [el.latitude * 12, el.longitude * 12];
    const off = cells.map((c) => Math.abs(c - Math.round(c)));
    if (Math.min(...off) > 0.4) return MARINE_GRID_SHIFT_DEG;
    if (Math.max(...off) < 0.1 && cells.some((c) => Math.round(c) % 3 !== 0)) return 0;
  }
  return null;
}

/** Five decimals, about a metre: enough to choose a cell of 9 km. */
function shifted(deg: number, by: number): number {
  return Math.round((deg + by) * 1e5) / 1e5;
}

/**
 * One Open-Meteo Marine request for all the points, one element per point in
 * the same order, `null` when it was refused or failed. Asked a second time
 * only when the answer shows that the grid is not the one it was written for.
 * May reject, like `fetch`.
 */
async function askMarine(
  points: { lat: number; lon: number }[],
  timeoutMs: number,
): Promise<(RawPoint | null)[] | null> {
  let answer: (RawPoint | null)[] = [];
  for (let attempt = 0; attempt < 2; attempt++) {
    const shift = gridShift;
    const lats = points.map((p) => shifted(p.lat, shift)).join(",");
    const lons = points
      .map((p) => shifted(p.lon, p.lon + shift > 180 ? shift - 360 : shift))
      .join(",");
    const resp = await fetch(`${MARINE_URL}?latitude=${lats}&longitude=${lons}&${MARINE_QUERY}`, {
      signal: AbortSignal.timeout(timeoutMs),
    });
    // A 429 is recorded for the screens to name the quota; it is not a
    // forecast, so it answers null like any other failure.
    if (await noteIfRefused(resp)) return null;
    if (!resp.ok) return null;
    const json: unknown = await resp.json();
    // Multi-coordinate answers with an array; a single coordinate comes back
    // as a bare object, so normalise before aligning to the points.
    const arr: unknown[] = Array.isArray(json) ? json : [json];
    answer = points.map((_, k) => (arr[k] ?? null) as RawPoint | null);
    const shown = marineGridShift(answer);
    if (shown === null || shown === shift) break;
    gridShift = shown;
  }
  return answer;
}

export async function fetchMarine(lat: number, lon: number): Promise<MarineHourly | null> {
  const key = marineCacheKey(lat, lon);
  const cached = cache.get(key);
  if (cached && isFresh(cached, Date.now())) {
    return cached.data;
  }
  const [startIso, endIso] = marcWindow();
  let raw: RawPoint | null;
  let overlay: MarcOverlay | null = null;
  try {
    // Coverage is resolved in parallel with the forecast, and the overlay
    // chains off it, so the only cost of asking is on a cold session: after
    // that the answer comes from memory or from localStorage.
    const [answer, marcOverlay] = await Promise.all([
      askMarine([{ lat, lon }], SPOT_TIMEOUT_MS),
      fetchMarcCoverage().then((atlases) =>
        fetchSpotOverlay(lat, lon, startIso, endIso, atlases),
      ),
    ]);
    if (!answer) return null;
    raw = answer[0];
    overlay = marcOverlay;
  } catch {
    return null;
  }
  const baseData = toMarineHourly(raw);
  if (!baseData) return null;
  const merged = mergeMarcOverlay(baseData, overlay);
  const told = toldUnknown(overlay);
  const shown = told ? withhold(merged, told) : merged;
  const data = await withUnderestimated(
    lat,
    lon,
    told?.fields.includes("current") ? shown : await withUnknown(lat, lon, shown),
  );
  storeBounded(cache, key, { data, fetchedAt: Date.now() }, CACHE_TTL, MARINE_CACHE_MAX);
  return data;
}

/** When the marine data of a point now in memory was fetched, null when none is. */
export function marineFetchedAt(lat: number, lon: number): number | null {
  return cache.get(marineCacheKey(lat, lon))?.fetchedAt ?? null;
}

/**
 * The atlas current of a point over hours that may be behind us, computed
 * again by the server and passed through the same rules as the table's.
 *
 * A tidal atlas gives yesterday as well as tomorrow. The global model does
 * not: null then, as for any failure, and nothing is made up in its place.
 */
export async function fetchAtlasCurrent(
  lat: number,
  lon: number,
  startMs: number,
  endMs: number,
): Promise<MarineHourly | null> {
  const overlay = await fetchMarcOverlay(
    lat, lon, new Date(startMs).toISOString(), new Date(endMs).toISOString(),
  );
  if (!overlay.covered || !overlay.times) return null;
  const none = overlay.times.map(() => null);
  const merged = mergeMarcOverlay(
    {
      time: overlay.times.map((t) => utcMsToParisIso(Date.parse(t))),
      wave_height_m: none,
      wave_period_s: none,
      wave_direction_deg: none,
      current_speed_kn: none,
      current_direction_to_deg: none,
      tide_height_m: none,
    },
    overlay,
  );
  const told = overlay.unknown ? fromOverlay(overlay.unknown) : null;
  if (told?.fields.includes("current")) return withhold(merged, told);
  return merged.current_source ? withUnknown(lat, lon, merged) : null;
}

/**
 * Blank what we know we do not know (domain/unknownCurrent): a documented
 * zone, or a pass the spot's source cannot see. Best-effort: a
 * failure to load the pass list leaves the data untouched.
 */
async function withUnknown(lat: number, lon: number, data: MarineHourly): Promise<MarineHourly> {
  try {
    const unknown = await unknownCurrentAt(lat, lon, data);
    return unknown ? withhold(data, unknown) : data;
  } catch {
    return data;
  }
}

/**
 * Stamp the pass next to a spot whose current the source was measured to read
 * too low. Where nothing was compared, the source is trusted: no mark.
 * Best-effort: a failure to load the pass list leaves the data untouched.
 */
async function withUnderestimated(lat: number, lon: number, data: MarineHourly): Promise<MarineHourly> {
  if (data.current_unknown) return data;
  try {
    const low = await underestimatedPassAt(lat, lon, data.current_source ?? GLOBAL_CURRENT_SOURCE);
    return low ? { ...data, underestimated: { zone: low.zone, max_spring_kt: low.maxSpringKt, ratio: low.ratio } } : data;
  } catch {
    return data;
  }
}

/**
 * Marine data for a whole route corridor, in ONE Open-Meteo request.
 *
 * The Marine endpoint takes comma-separated coordinates and answers with an
 * array in the same order, exactly like the forecast endpoint the wind
 * corridor already uses. Asking point by point cost one request per corridor
 * point: 14 of them measured on a 63 NM Mediterranean leg, each a round trip
 * of its own on a browser that opens six connections at a time.
 *
 * The MARC overlay is per location by nature, but it no longer costs a request
 * per location: it is asked only where an atlas could answer, and those points
 * travel together in one POST (see `fetchMarcOverlays`).
 *
 * Results land in the same 30-minute per-point cache `fetchMarine` uses, so a
 * spot already looked at costs nothing here, and a corridor point looked at
 * here costs nothing on the spot page.
 */
export async function fetchMarineCorridor(
  coords: { lat: number; lon: number }[],
): Promise<(MarineHourly | null)[]> {
  const out: (MarineHourly | null)[] = coords.map(() => null);
  if (coords.length === 0) return out;

  // What the cache already holds, and what has to be asked for. Two plans
  // over the same route share most of their points, so a boat change or a
  // departure tweak usually finds everything here.
  const now = Date.now();
  const missing: number[] = [];
  const indicesByKey = new Map<string, number[]>();
  for (let i = 0; i < coords.length; i++) {
    const key = marineCacheKey(coords[i].lat, coords[i].lon);
    const hit = cache.get(key);
    if (hit && isFresh(hit, now)) {
      out[i] = hit.data;
      continue;
    }
    const seen = indicesByKey.get(key);
    if (seen) {
      // Same grid cell as an earlier point: one request answers both.
      seen.push(i);
      continue;
    }
    indicesByKey.set(key, [i]);
    missing.push(i);
  }
  if (missing.length === 0) return out;

  // The overlays depend on the coverage alone, not on the forecast: asked
  // here, they travel while Open-Meteo answers instead of after it. They used
  // to wait for it, and on a slow link the plan paid the two in a row. Never
  // rejects: an overlay that fails is a point without one.
  const [startIso, endIso] = marcWindow();
  const missingPoints = missing.map((i) => coords[i]);
  const overlaysPromise = fetchMarcCoverage()
    .then((atlases) => fetchMarcOverlays(missingPoints, startIso, endIso, atlases))
    .catch(() => missingPoints.map((): MarcOverlay | null => null));

  let byMissingIndex: (RawPoint | null)[];
  try {
    const answer = await askMarine(missingPoints, CORRIDOR_TIMEOUT_MS);
    if (!answer) return out;
    byMissingIndex = answer;
  } catch {
    return out;
  }

  const overlays = await overlaysPromise;

  const fetchedAt = Date.now();
  for (let k = 0; k < missing.length; k++) {
    const i = missing[k];
    const baseData = toMarineHourly(byMissingIndex[k]);
    if (!baseData) continue;
    // Documented zones only: the pass rule needs the 360 kB gap file, and
    // the passage engine applies it again on the server for every leg.
    const merged = mergeMarcOverlay(baseData, overlays[k]);
    const told = toldUnknown(overlays[k]);
    const shown = told ? withhold(merged, told) : merged;
    const zone = told?.fields.includes("current") ? null : unknownZoneAt(coords[i].lat, coords[i].lon);
    const data = zone ? withhold(shown, zone) : shown;
    const key = marineCacheKey(coords[i].lat, coords[i].lon);
    storeBounded(cache, key, { data, fetchedAt }, CACHE_TTL, MARINE_CACHE_MAX);
    for (const idx of indicesByKey.get(key) ?? [i]) out[idx] = data;
  }
  return out;
}

/** Test seam: drop every cached point, and what was learned of the grid. Not
    used by the app. */
export function clearMarineCache(): void {
  cache.clear();
  gridShift = MARINE_GRID_SHIFT_DEG;
}

export function isCurrentsRelevant(marine: MarineHourly | null): boolean {
  if (!marine) return false;
  // Withheld currents still get their tab: it is where the spot says why. So
  // do the global model's when the atlases did not answer: 0.1 kt there may
  // be 7 kt in the atlas.
  if (marine.current_unknown || marine.atlas_unreachable) return true;
  return marine.current_speed_kn.some(
    (v): v is number => v != null && v >= CURRENT_RELEVANCE_THRESHOLD_KN
    // A pass read at 2 % of its current looks calm: the tab is where it says so.
  ) || marine.underestimated != null;
}

export function isTidesRelevant(marine: MarineHourly | null): boolean {
  if (!marine) return false;
  // Prefer ZH (chart-datum) heights when MARC covers — same range as MSL since
  // ZH is a linear shift by z0, so the threshold check is unchanged.
  const series = marine.tide_height_zh_m ?? marine.tide_height_m;
  const valid = series.filter((v): v is number => v != null);
  if (valid.length === 0) return false;
  return Math.max(...valid) - Math.min(...valid) >= TIDE_RANGE_RELEVANCE_THRESHOLD_M;
}

export function isWavesRelevant(marine: MarineHourly | null): boolean {
  // Waves are always relevant offshore; show the pill whenever any Hs is
  // present. Coastal-only spots without Marine coverage will see the pill
  // hidden.
  if (!marine) return false;
  return marine.wave_height_m.some((v) => v != null);
}
