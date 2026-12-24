// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import type { ModelForecast, HourlyData } from "../types";
import {
  ACTIVE_LIMIT,
  activeModels,
  loadModelConfig,
  type ModelName,
} from "../config/modelConfig";
import { CORRIDOR_TIMEOUT_MS, SPOT_TIMEOUT_MS } from "./deadline";
import { noteIfRefused } from "./openMeteoQuota";
import { storeBounded } from "./boundedCache";

const MODEL_ENDPOINTS: Record<ModelName, { endpoint: string; extraParams?: string }> = {
  AROME: {
    // arome_france_hd is the 1.5 km high-resolution Météo-France AROME. The
    // 2.5 km arome_france variant was dropped: same horizon, same cadence,
    // lower resolution, and 1.5 km better captures coastal sheltering and
    // thermal effects on complex terrain (Med, Bretagne sud).
    endpoint: "https://api.open-meteo.com/v1/meteofrance",
    extraParams: "&models=arome_france_hd",
  },
  ARPEGE_EU: {
    endpoint: "https://api.open-meteo.com/v1/meteofrance",
    extraParams: "&models=arpege_europe",
  },
  ARPEGE_W: {
    endpoint: "https://api.open-meteo.com/v1/meteofrance",
    extraParams: "&models=arpege_world",
  },
  ICON: { endpoint: "https://api.open-meteo.com/v1/dwd-icon" },
  ICON_GLOBAL: {
    endpoint: "https://api.open-meteo.com/v1/dwd-icon",
    extraParams: "&models=icon_global",
  },
  ICON_D2: {
    endpoint: "https://api.open-meteo.com/v1/dwd-icon",
    extraParams: "&models=icon_d2",
  },
  ECMWF: { endpoint: "https://api.open-meteo.com/v1/ecmwf" },
  ECMWF_AIFS: {
    endpoint: "https://api.open-meteo.com/v1/ecmwf",
    extraParams: "&models=ecmwf_aifs025",
  },
  GFS: { endpoint: "https://api.open-meteo.com/v1/gfs" },
  UKMO: {
    endpoint: "https://api.open-meteo.com/v1/ukmo",
    extraParams: "&models=ukmo_global_deterministic_10km",
  },
  UKMO_UK: {
    endpoint: "https://api.open-meteo.com/v1/ukmo",
    extraParams: "&models=ukmo_uk_deterministic_2km",
  },
  GEM: { endpoint: "https://api.open-meteo.com/v1/gem" },
  DMI_HARMONIE: {
    // DMI has no dedicated /v1/dmi endpoint on Open-Meteo; we route via the
    // unified /v1/forecast endpoint with an explicit `&models=` filter. A
    // single-model request still returns unsuffixed `hourly.*` keys, so the
    // existing payload parser works unchanged.
    endpoint: "https://api.open-meteo.com/v1/forecast",
    extraParams: "&models=dmi_harmonie_arome_europe",
  },
  METNO_NORDIC: { endpoint: "https://api.open-meteo.com/v1/metno" },
};

const HOURLY_PARAMS =
  "hourly=wind_speed_10m,wind_direction_10m,wind_gusts_10m,weather_code,is_day&wind_speed_unit=kn&timezone=Europe/Paris";
/** A week, which is as far as a passage is ever planned. */
const DEFAULT_DAYS = 7;
const PARAMS = `${HOURLY_PARAMS}&forecast_days=${DEFAULT_DAYS}`;

const cache = new Map<string, { models: ModelForecast[]; fetchedAt: number }>();
const CACHE_TTL = 30 * 60 * 1000;
// One entry per spot looked at, 60 to 110 KiB each. Thirty covers a session
// that goes back and forth between its spots; the rest is refetched.
const SPOT_CACHE_MAX = 30;

/**
 * Sanitize the gust series so that physically impossible values (gust < wind)
 * are dropped to `null`.
 *
 * Why this is needed: GFS surface gust diagnostics are unreliable in the
 * Mediterranean at low-to-moderate wind speeds — Open-Meteo passes them through
 * as-is, so we can routinely observe `wind_gusts_10m < wind_speed_10m` in the
 * upstream payload (verified live, see PR 1.1). A gust by definition is the
 * maximum wind over the preceding interval, so it cannot be lower than the
 * mean wind speed.
 *
 * We do not fabricate a value (no clamping to wind speed): we drop the gust
 * to `null`, and the front renders the cell with the wind speed only. This
 * keeps the UI honest about missing data rather than displaying a synthetic
 * gust equal to the mean wind.
 *
 * Mutates a shallow copy of `hourly` and returns it. Other arrays (time,
 * direction, weather_code) are passed through unchanged.
 */
export function sanitizeHourly(hourly: HourlyData): HourlyData {
  const speeds = hourly.wind_speed_10m;
  const gusts = hourly.wind_gusts_10m;
  const len = Math.min(speeds.length, gusts.length);

  const cleanedGusts: (number | null)[] = new Array(gusts.length);
  for (let i = 0; i < gusts.length; i++) {
    cleanedGusts[i] = gusts[i];
  }
  for (let i = 0; i < len; i++) {
    const w = speeds[i];
    const g = gusts[i];
    if (w != null && g != null && g < w) {
      cleanedGusts[i] = null;
    }
  }

  return {
    ...hourly,
    wind_gusts_10m: cleanedGusts,
  };
}

/** Whether the service itself is in trouble (5xx, a proxy's page), as opposed
    to a 400: that is how it says that a point is outside a model's grid. */
function isOutage(resp: Response): boolean {
  return resp.status >= 400 && resp.status !== 400;
}

// Fetch a single model's wind forecast. Returns null when the upstream call
// fails OR when the payload has no ``hourly`` block (typical Open-Meteo
// response shape when the requested point is outside the model grid, e.g.
// AROME France queried at the Danish coast). The caller uses null to drive
// the per-slot fallback to the next priority model.
//
// A 429 is null too, but `refused` says so: a spent quota is not a gap in
// coverage, and the caller must not walk the fallback models over it. The
// same goes for `failed`: no answer, or an outage of the service.
async function fetchOneModel(
  name: ModelName,
  base: string,
): Promise<{ forecast: ModelForecast | null; refused: boolean; failed?: boolean }> {
  const endpoint = MODEL_ENDPOINTS[name];
  try {
    const resp = await fetch(`${endpoint.endpoint}${base}${endpoint.extraParams || ""}`, {
      signal: AbortSignal.timeout(SPOT_TIMEOUT_MS),
    });
    if (await noteIfRefused(resp)) return { forecast: null, refused: true };
    if (isOutage(resp)) return { forecast: null, refused: false, failed: true };
    const data = await resp.json();
    if (!data.hourly) return { forecast: null, refused: false };
    return { forecast: { modelName: name, hourly: sanitizeHourly(data.hourly) }, refused: false };
  } catch {
    // No answer at all (offline, network error): not a model without
    // coverage, so the caller must not cache it as one.
    return { forecast: null, refused: false, failed: true };
  }
}

/** The wind at a spot. */
export interface SpotWind {
  models: ModelForecast[];
  /** Epoch ms of the fetch, which may be up to `CACHE_TTL` ago. */
  fetchedAt: number;
  /** One model at least got no answer: an empty list is then an outage, not
      a point without data. */
  failed: boolean;
}

export async function fetchAllModels(
  lat: number,
  lon: number
): Promise<SpotWind> {
  const config = loadModelConfig();
  const top = activeModels(config);
  const fallbackPool = config.order.slice(ACTIVE_LIMIT);
  // Cache key includes the FULL order (not just the active subset) because
  // the fallback chain depends on what comes after the top N. Two users with
  // the same top 4 but different "Ignorés" lists would resolve to different
  // tables on a spot where one of the top 4 doesn't cover.
  const cacheKey = `${lat.toFixed(4)},${lon.toFixed(4)}|${config.order.join(",")}`;
  const cached = cache.get(cacheKey);
  if (cached && Date.now() - cached.fetchedAt < CACHE_TTL) {
    return { ...cached, failed: false };
  }

  const base = `?latitude=${lat}&longitude=${lon}&${PARAMS}`;

  // Phase 1: fire the top N models in parallel (preserves the previous
  // behaviour when the spot is fully covered).
  const phase1 = await Promise.all(top.map((m) => fetchOneModel(m, base)));

  // Phase 2: for each top slot that came back null, walk the user's
  // "Ignorés" list sequentially until one returns data. Each fallback
  // model is consumed at most once (so two failed top slots won't both
  // try to claim the same fallback).
  //
  // Not over a refusal, though: a spent quota answers every model the same
  // way, and the walk was up to a dozen requests refused one after the
  // other. The table shows the quota instead (see `openMeteoQuota.ts`). Nor
  // over a model that got no answer: it may well cover the point.
  let refused = phase1.some((r) => r.refused);
  let failed = phase1.some((r) => r.failed === true);
  const pool = [...fallbackPool];
  const slots: (ModelForecast | null)[] = phase1.map((r) => r.forecast);
  for (let i = 0; i < slots.length && !refused; i++) {
    if (slots[i] != null || phase1[i].failed) continue;
    const originalSlot = top[i];
    while (pool.length > 0) {
      const candidate = pool.shift() as ModelName;
      const result = await fetchOneModel(candidate, base);
      if (result.refused) {
        refused = true;
        break;
      }
      if (result.failed) failed = true;
      if (result.forecast != null) {
        slots[i] = { ...result.forecast, fellBackFrom: originalSlot };
        break;
      }
    }
  }

  // Drop slots where even the full fallback pool didn't yield a covering
  // model (rare: would need a spot outside every grid in the user's config).
  const models = slots.filter((s): s is ModelForecast => s != null);
  // A refusal is not a forecast: caching it would pin the empty table until
  // the TTL runs out, past the moment the quota may be back. Nor is a request
  // that never got an answer: cached, a phone that lost its signal kept an
  // empty table for half an hour after the network came back.
  const fetchedAt = Date.now();
  if (!refused && !failed) {
    storeBounded(cache, cacheKey, { models, fetchedAt }, CACHE_TTL, SPOT_CACHE_MAX);
  }
  return { models, fetchedAt, failed };
}

// Per-point cache for corridor wind, mirroring the 30 min TTL of
// `fetchAllModels`. Without it, every recompute of a plan (boat change,
// departure tweak, switch to arrival-time mode) refetched the whole corridor:
// up to 4 requests and ~1.1 MB uncompressed for a 200 NM route whose points
// had not moved. Keyed per point rather than per corridor so two plans that
// only differ by a waypoint still reuse everything they have in common.
const corridorCache = new Map<string, { models: ModelForecast[]; fetchedAt: number }>();

// 150 points is about seven long corridors kept warm (a route is sampled at 21
// points at most). An entry is 60 to 110 KiB, and moving one waypoint shifts
// every interpolated point of the corridor, so each reshaped route adds a
// corridor's worth of new keys: at the former cap of 600 a session of route
// edits held 40 to 60 MB. Expired entries go first, then the oldest
// insertions (see `storeBounded`).
const CORRIDOR_CACHE_MAX = 150;

// 4 decimals is ~11 m, well under the finest model grid (AROME, 1.5 km), so
// two keys that differ below that resolution would have returned the same
// forecast anyway. The model list is part of the key because an entry holds
// exactly the chain that was asked for.
function corridorKey(coord: { lat: number; lon: number }, models: ModelName[], days: number): string {
  return `${coord.lat.toFixed(4)},${coord.lon.toFixed(4)}|${models.join(",")}|${days}`;
}

function storeCorridorPoint(key: string, models: ModelForecast[], fetchedAt: number): void {
  storeBounded(corridorCache, key, { models, fetchedAt }, CACHE_TTL, CORRIDOR_CACHE_MAX);
}

/** Test seam: drop every cached corridor point. Not used by the app. */
export function clearWindCorridorCache(): void {
  corridorCache.clear();
}

// Fetch wind for a whole route corridor in one request PER MODEL, using
// Open-Meteo's multi-coordinate support (comma-separated latitude/longitude →
// a JSON array, one element per coordinate, order preserved). This collapses
// the corridor's wind fetch from models×points requests down to `models`
// requests, which matters because the browser caps ~6 concurrent connections
// per host: fewer requests = fewer serialized waves = lower wall-clock.
//
// `days` is the horizon asked of every model, and part of the cache key: a
// seven-day plan corridor and a twelve-day comparison corridor cover the same
// points and must not be served one for the other.
//
// Returns, per coordinate (same order as `coords`), the list of ModelForecast
// that returned data there. A model with no `hourly` at a coordinate (point
// outside its grid) is simply omitted for that coordinate; the server's
// per-segment fallback chain handles the gap. No per-slot substitution here
// (unlike fetchAllModels) — the corridor cache carries the full model chain,
// so coverage falls back server-side instead.
export async function fetchWindCorridor(
  coords: { lat: number; lon: number }[],
  models: ModelName[],
  days: number = DEFAULT_DAYS,
): Promise<ModelForecast[][]> {
  const out: ModelForecast[][] = coords.map(() => []);
  if (coords.length === 0 || models.length === 0) return out;

  // Split the corridor into what the cache already holds and what is missing.
  // Two successive plans over the same route share most of their points, so a
  // boat change or a departure tweak usually finds everything here.
  const now = Date.now();
  const missing: number[] = [];
  for (let i = 0; i < coords.length; i++) {
    const hit = corridorCache.get(corridorKey(coords[i], models, days));
    if (hit && now - hit.fetchedAt < CACHE_TTL) {
      out[i] = hit.models;
    } else {
      missing.push(i);
    }
  }
  if (missing.length === 0) return out;

  const lats = missing.map((i) => coords[i].lat).join(",");
  const lons = missing.map((i) => coords[i].lon).join(",");
  const base = `?latitude=${lats}&longitude=${lons}&${HOURLY_PARAMS}&forecast_days=${days}`;

  const perModel = await Promise.all(
    models.map(async (name) => {
      const endpoint = MODEL_ENDPOINTS[name];
      try {
        const resp = await fetch(`${endpoint.endpoint}${base}${endpoint.extraParams || ""}`, {
          signal: AbortSignal.timeout(CORRIDOR_TIMEOUT_MS),
        });
        // A refusal used to parse as a body without `hourly`, i.e. as a
        // corridor outside every grid, and was cached as such for half an
        // hour. It is a failed batch: served empty, never stored.
        // An outage answers the same way, a JSON body without `hourly`.
        if ((await noteIfRefused(resp)) || isOutage(resp)) return { name, arr: [] as unknown[], ok: false };
        const data = await resp.json();
        // Multi-coordinate → array; a 1-coord request may come back as a bare
        // object, so normalize to an array aligned to `missing`.
        const arr: unknown[] = Array.isArray(data) ? data : [data];
        return { name, arr, ok: true };
      } catch {
        return { name, arr: [] as unknown[], ok: false };
      }
    }),
  );

  // The response array is aligned to `missing`, not to `coords`: map back
  // through the index list before writing into `out`.
  const fetched: ModelForecast[][] = missing.map(() => []);
  for (const { name, arr } of perModel) {
    for (let k = 0; k < missing.length; k++) {
      const el = arr[k] as { hourly?: HourlyData } | undefined;
      if (el && el.hourly) {
        fetched[k].push({ modelName: name, hourly: sanitizeHourly(el.hourly) });
      }
    }
  }

  // An empty list is a legitimate answer (point outside every grid), so it is
  // worth caching. A request that threw is not: caching it would pin a network
  // blip for half an hour, so a failed batch is served but not stored.
  const cacheable = perModel.every((m) => m.ok);
  for (let k = 0; k < missing.length; k++) {
    out[missing[k]] = fetched[k];
    if (cacheable) {
      storeCorridorPoint(corridorKey(coords[missing[k]], models, days), fetched[k], now);
    }
  }
  return out;
}
