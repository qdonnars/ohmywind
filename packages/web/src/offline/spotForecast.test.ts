// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  KEPT_AFTER_MS,
  SEA_GRACE_MS,
  SEA_LIMIT_MS,
  loadSpotForecast,
  type SpotForecast,
  type SpotForecastDeps,
} from "./spotForecast";
import type { CachedForecast, ForecastStore } from "./forecastStore";
import type { SpotWind } from "../api/openmeteo";
import type { MarineHourly, ModelForecast, Spot } from "../types";

const NOW = Date.UTC(2026, 10, 17, 8, 0);
const spot: Spot = { name: "Porquerolles", latitude: 43.0, longitude: 6.2 };

function model(times: string[]): ModelForecast {
  return {
    modelName: "AROME",
    hourly: {
      time: times,
      wind_speed_10m: times.map(() => 12),
      wind_direction_10m: times.map(() => 300),
      wind_gusts_10m: times.map(() => 20),
      weather_code: times.map(() => 0),
    },
  };
}

function wind(models: ModelForecast[], failed = false): SpotWind {
  return { models, fetchedAt: NOW, failed };
}

function deps(overrides: Partial<SpotForecastDeps> & { cached?: CachedForecast | null } = {}): SpotForecastDeps {
  const store: ForecastStore = {
    save: vi.fn(() => Promise.resolve()),
    load: vi.fn(() => Promise.resolve(overrides.cached ?? null)),
  };
  return {
    fetchModels: vi.fn(() => Promise.resolve(wind([model(["2026-11-17T09:00"])]))),
    fetchSea: vi.fn(() => Promise.resolve(null)),
    store,
    nowHour: () => "2026-11-17T09",
    now: () => NOW,
    ...overrides,
  };
}

const cached: CachedForecast = {
  v: 1,
  key: "43.0000,6.2000",
  spot,
  models: [model(["2026-11-16T09:00", "2026-11-17T09:00", "2026-11-17T10:00"])],
  marine: null,
  fetchedAt: NOW - 30 * 3_600_000,
  last: true,
};

describe("loadSpotForecast", () => {
  it("keeps a fresh answer on the device and shows it undated", async () => {
    const d = deps();
    const out = await loadSpotForecast(spot, { online: true, savedSpots: [] }, d);
    expect(out.cachedAt).toBeNull();
    expect(out.fetchedAt).toBe(NOW);
    expect(out.models).toHaveLength(1);
    expect(d.store.save).toHaveBeenCalledTimes(1);
  });

  it("offline: reads the device without asking the network, dated and trimmed", async () => {
    const d = deps({ cached });
    const out = await loadSpotForecast(spot, { online: false, savedSpots: [] }, d);
    expect(d.fetchModels).not.toHaveBeenCalled();
    expect(out.cachedAt).toBe(cached.fetchedAt);
    expect(out.models[0].hourly.time).toEqual(["2026-11-17T09:00", "2026-11-17T10:00"]);
  });

  it("falls back to the device when the network gives nothing", async () => {
    const d = deps({ cached, fetchModels: vi.fn(() => Promise.resolve(wind([], true))) });
    const out = await loadSpotForecast(spot, { online: true, savedSpots: [] }, d);
    expect(out.cachedAt).toBe(cached.fetchedAt);
    expect(d.store.save).not.toHaveBeenCalled();
  });

  it("answers empty with nothing anywhere", async () => {
    const out = await loadSpotForecast(spot, { online: false, savedSpots: [] }, deps());
    expect(out).toMatchObject({ models: [], marine: null, cachedAt: null, failed: false });
  });

  it("tells a service that does not answer from a point without data", async () => {
    const load = (failed: boolean) =>
      loadSpotForecast(spot, { online: true, savedSpots: [] }, deps({ fetchModels: () => Promise.resolve(wind([], failed)) }));
    expect((await load(true)).failed).toBe(true);
    expect((await load(false)).failed).toBe(false);
  });
});

describe("loadSpotForecast on a slow or silent network", () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });
  afterEach(() => {
    vi.useRealTimers();
  });

  const never = <T,>() => new Promise<T>(() => {});
  const later = <T,>(value: T, ms: number) => new Promise<T>((r) => setTimeout(() => r(value), ms));
  const sea = (height: number): MarineHourly => {
    const time = ["2026-11-17T09:00", "2026-11-17T10:00"];
    const none = time.map(() => null);
    return {
      time,
      wave_height_m: time.map(() => height),
      wave_period_s: none,
      wave_direction_deg: none,
      current_speed_kn: none,
      current_direction_to_deg: none,
      tide_height_m: none,
    };
  };
  function start(d: SpotForecastDeps) {
    const seen: SpotForecast[] = [];
    const done = loadSpotForecast(spot, { online: true, savedSpots: [], onProgress: (p) => seen.push(p) }, d);
    return { seen, done };
  }

  it("shows the wind without waiting for the sea, then the sea", async () => {
    const { seen, done } = start(deps({ fetchSea: () => later(sea(1.2), 6000) }));
    await vi.advanceTimersByTimeAsync(SEA_GRACE_MS);
    expect(seen).toMatchObject([{ sea: "pending", marine: null, cachedAt: null }]);
    expect(seen[0].models).toHaveLength(1);
    await vi.advanceTimersByTimeAsync(6000);
    expect(await done).toMatchObject({ sea: "ready", marine: { wave_height_m: [1.2, 1.2] } });
  });

  it("lands both at once on an ordinary network", async () => {
    const { seen, done } = start(deps({ fetchSea: () => later(sea(1.2), 200) }));
    await vi.advanceTimersByTimeAsync(200);
    expect((await done).sea).toBe("ready");
    expect(seen).toEqual([]);
  });

  it("shows the forecast kept on the device, dated, while the wind is slow, then the new one", async () => {
    const d = deps({ cached, fetchModels: () => later(wind([model(["2026-11-17T09:00"])]), 12_000) });
    const { seen, done } = start(d);
    await vi.advanceTimersByTimeAsync(KEPT_AFTER_MS);
    expect(seen).toMatchObject([{ cachedAt: cached.fetchedAt }]);
    await vi.advanceTimersByTimeAsync(12_000);
    expect((await done).cachedAt).toBeNull();
  });

  it("does not keep a late answer over the spot looked at since", async () => {
    const d = deps();
    await loadSpotForecast(spot, { online: true, savedSpots: [], isCurrent: () => false }, d);
    expect(d.store.save).not.toHaveBeenCalled();
  });

  it("gives the sea up in the end, and says so", async () => {
    const { done } = start(deps({ fetchSea: () => never() }));
    await vi.advanceTimersByTimeAsync(SEA_LIMIT_MS);
    expect(await done).toMatchObject({ sea: "failed", marine: null, cachedAt: null });
  });

  it("keeps the last sea under its own date when only the wind answers", async () => {
    const withSea = { ...cached, marine: sea(2) };
    const d = deps({ cached: withSea });
    const { done } = start(d);
    await vi.advanceTimersByTimeAsync(0);
    expect(await done).toMatchObject({
      cachedAt: null,
      seaCachedAt: cached.fetchedAt,
      marine: { wave_height_m: [2, 2] },
    });
    // Kept on the device the same way: the sea does not get younger there.
    expect(d.store.save).toHaveBeenCalledWith(
      expect.objectContaining({ fetchedAt: NOW, marineFetchedAt: cached.fetchedAt }),
      expect.anything(),
    );
    const again = await loadSpotForecast(spot, { online: false, savedSpots: [] }, deps({
      cached: { ...withSea, fetchedAt: NOW, marineFetchedAt: cached.fetchedAt },
    }));
    expect(again).toMatchObject({ cachedAt: NOW, seaCachedAt: cached.fetchedAt });
  });
});
