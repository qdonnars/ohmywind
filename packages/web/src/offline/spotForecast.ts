// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import type { MarineHourly, ModelForecast, Spot } from "../types";
import { fetchAllModels, type SpotWind } from "../api/openmeteo";
import { fetchMarine } from "../api/marine";
import { nowParisHourPrefix } from "../domain/datetime";
import { forecastStore, spotKey, type ForecastStore } from "./forecastStore";
import { trimPastHours } from "./freshness";
import { requestPersistentStorage } from "./persistentStorage";

export interface SpotForecast {
  models: ModelForecast[];
  marine: MarineHourly | null;
  /** Epoch ms of the fetch of `models`, wherever they were read from. Null
      with nothing to show. */
  fetchedAt: number | null;
  /** The same date when the forecast comes from the device, null when the
      network gave it: the screens put it forward in the first case. */
  cachedAt: number | null;
  /** The same for the sea alone, when it did not answer and the wind did:
      each of the two keeps its own date. */
  seaCachedAt: number | null;
  /** Where the sea stands: here, on its way, or without an answer. */
  sea: "ready" | "pending" | "failed";
  /** Nothing to show because the weather service did not answer, as opposed
      to a point it has no data for. */
  failed: boolean;
}

export interface SpotForecastDeps {
  fetchModels: (lat: number, lon: number) => Promise<SpotWind>;
  fetchSea: (lat: number, lon: number) => Promise<MarineHourly | null>;
  store: ForecastStore;
  nowHour: () => string;
  now: () => number;
}

const defaultDeps: SpotForecastDeps = {
  fetchModels: fetchAllModels,
  fetchSea: fetchMarine,
  store: forecastStore,
  nowHour: nowParisHourPrefix,
  now: Date.now,
};

/** How long the wind may take before the forecast kept on the device is shown
    in the meantime. */
export const KEPT_AFTER_MS = 4000;
/** How long the wind waits for the sea, so that the two land together on an
    ordinary network. */
export const SEA_GRACE_MS = 500;
/** Beyond this the sea has no answer, whatever it is waiting for. */
export const SEA_LIMIT_MS = 30_000;

const LATE = Symbol("late");

/** `promise`, or `LATE` once `ms` have gone by. */
function within<T>(promise: Promise<T>, ms: number): Promise<T | typeof LATE> {
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => resolve(LATE), ms);
    promise.then(resolve, reject).finally(() => clearTimeout(timer));
  });
}

/**
 * The explorer's forecast for a spot: from the network when it answers, from
 * the device otherwise.
 *
 * - `online` false (the browser reports no link at all): straight to the
 *   device, without waiting for requests that cannot succeed.
 * - Otherwise the network first. A wind answer is kept on the device for the
 *   next time it cannot answer; an empty one (every model failed, quota
 *   spent, captive portal) falls back to the device.
 *
 * `onProgress`, when given, hears what can already be shown while the rest is
 * on its way: the forecast kept on the device when the wind is slow to
 * answer, then the wind without the sea when the sea is. The promise carries
 * the last word.
 *
 * The forecast read back loses the hours already behind us
 * (`trimPastHours`); one with nothing left is no forecast.
 */
export async function loadSpotForecast(
  spot: Spot,
  options: {
    online: boolean;
    savedSpots: readonly Spot[];
    onProgress?: (partial: SpotForecast) => void;
    /** False once another spot is on screen: this one, answering late, must
        not take its place as the last spot kept on the device. */
    isCurrent?: () => boolean;
  },
  deps: SpotForecastDeps = defaultDeps,
): Promise<SpotForecast> {
  const { latitude: lat, longitude: lon } = spot;
  const { onProgress } = options;

  const readKept = async (): Promise<SpotForecast | null> => {
    const cached = await deps.store.load(lat, lon, deps.now());
    const trimmed = cached ? trimPastHours(cached.models, cached.marine, deps.nowHour()) : null;
    if (!cached || !trimmed) return null;
    return {
      ...trimmed,
      fetchedAt: cached.fetchedAt,
      cachedAt: cached.fetchedAt,
      seaCachedAt: trimmed.marine ? (cached.marineFetchedAt ?? null) : null,
      sea: trimmed.marine ? "ready" : "failed",
      failed: false,
    };
  };

  if (!options.online) {
    return (
      (await readKept()) ??
      { models: [], marine: null, fetchedAt: null, cachedAt: null, seaCachedAt: null, sea: "failed", failed: false }
    );
  }

  const seaAnswer = within(deps.fetchSea(lat, lon), SEA_LIMIT_MS)
    .then((sea) => (sea === LATE ? null : sea))
    .catch(() => null);
  const windAnswer = deps.fetchModels(lat, lon);

  if (onProgress && (await within(windAnswer, KEPT_AFTER_MS)) === LATE) {
    const kept = await readKept();
    if (kept) onProgress({ ...kept, sea: kept.marine ? "ready" : "pending" });
  }
  const { models, fetchedAt, failed } = await windAnswer;

  if (models.length === 0) {
    const kept = await readKept();
    if (kept) return kept;
    const marine = await seaAnswer;
    return { models, marine, fetchedAt: null, cachedAt: null, seaCachedAt: null, sea: marine ? "ready" : "failed", failed };
  }

  const fresh = { models, fetchedAt, cachedAt: null, seaCachedAt: null, failed: false } as const;
  if (onProgress && (await within(seaAnswer, SEA_GRACE_MS)) === LATE) {
    onProgress({ ...fresh, marine: null, sea: "pending" });
  }
  let marine = await seaAnswer;
  let seaCachedAt: number | null = null;
  if (!marine) {
    // No answer for the sea: the last one the device has, under its own date
    // rather than the wind's.
    const kept = await readKept();
    marine = kept?.marine ?? null;
    if (kept?.marine) seaCachedAt = kept.seaCachedAt ?? kept.cachedAt;
  }
  const answer: SpotForecast = { ...fresh, marine, seaCachedAt, sea: marine ? "ready" : "failed" };
  if (options.isCurrent?.() === false) return answer;
  const savedKeys = new Set(options.savedSpots.map((s) => spotKey(s.latitude, s.longitude)));
  void deps.store
    .save(
      { spot, models, marine, fetchedAt, ...(seaCachedAt !== null ? { marineFetchedAt: seaCachedAt } : {}) },
      savedKeys,
    )
    .then(() => requestPersistentStorage());
  return answer;
}
