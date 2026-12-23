// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { fetchAtlasCurrent, fetchMarine, marineFetchedAt } from "../api/marine";
import { parisIsoToUtcMs } from "../domain/datetime";
import { GLOBAL_CURRENT_SOURCE } from "../domain/tidalGaps";
import { forecastStore } from "../offline/forecastStore";
import type { MarineHourly } from "../types";
import { lastRegularTurn, type CurrentSeries } from "./turns";

/**
 * What the app announced at a point, hour by hour, today and yesterday.
 *
 * The same data as the table of the currents, through the same functions: the
 * forecast in memory or just fetched, or the one kept on the device. Hours
 * already gone from it are computed again by the server where a tidal atlas
 * gives them, and say so (`recomputed`). The global model keeps no past: an
 * hour we can no longer show is an hour with no announced value.
 */

const HOUR = 3_600_000;

export interface AnnouncedHour {
  /** UTC milliseconds, on the hour. */
  at: number;
  speedKn: number;
  directionToDeg: number;
  source: string;
  atlasVersion: string | null;
  /** When it was loaded from the server. */
  loadedAt: number;
  origin: "displayed" | "recomputed";
}

export interface AnnouncedCurrent {
  /** We know that we do not know the current here, and say so on screen. */
  withheld: boolean;
  hours: AnnouncedHour[];
}

function hoursOf(
  marine: MarineHourly | null,
  loadedAt: number,
  origin: AnnouncedHour["origin"],
): AnnouncedHour[] {
  if (!marine) return [];
  return marine.time.flatMap((time, i) => {
    const speedKn = marine.current_speed_kn[i];
    const directionToDeg = marine.current_direction_to_deg[i];
    if (speedKn == null || directionToDeg == null) return [];
    return [{
      at: parisIsoToUtcMs(time),
      speedKn,
      directionToDeg,
      source: marine.current_source ?? GLOBAL_CURRENT_SOURCE,
      atlasVersion: marine.atlas_version ?? null,
      loadedAt,
      origin,
    }];
  });
}

export interface AnnouncedDeps {
  fetchSea: typeof fetchMarine;
  fetchedAt: typeof marineFetchedAt;
  fetchAtlas: typeof fetchAtlasCurrent;
  store: Pick<typeof forecastStore, "load">;
}

const defaultDeps: AnnouncedDeps = {
  fetchSea: fetchMarine,
  fetchedAt: marineFetchedAt,
  fetchAtlas: fetchAtlasCurrent,
  store: forecastStore,
};

/** Far enough back for the change before yesterday's first hour, and for the
    regular rhythm around it to be judged. */
const BACK_MS = 60 * HOUR;

export async function loadAnnouncedCurrent(
  lat: number,
  lon: number,
  options: { now: number; online: boolean },
  deps: AnnouncedDeps = defaultDeps,
): Promise<AnnouncedCurrent> {
  const { now, online } = options;
  const floor = Math.floor((now - BACK_MS) / HOUR) * HOUR;
  const [stored, live, past] = await Promise.all([
    deps.store.load(lat, lon, now),
    online ? deps.fetchSea(lat, lon) : null,
    online ? deps.fetchAtlas(lat, lon, floor, floor + BACK_MS + 8 * HOUR) : null,
  ]);
  const shown = live ?? stored?.marine ?? past;
  if (shown?.current_unknown) return { withheld: true, hours: [] };

  // Most faithful first: what is on screen, what was on screen when this
  // forecast was kept, then what the server computes again.
  const byHour = new Map<number, AnnouncedHour>();
  for (const hour of [
    ...hoursOf(live, deps.fetchedAt(lat, lon) ?? now, "displayed"),
    ...hoursOf(stored?.marine ?? null, stored?.fetchedAt ?? now, "displayed"),
    ...hoursOf(past?.current_unknown ? null : past, now, "recomputed"),
  ]) {
    if (hour.at >= floor && !byHour.has(hour.at)) byHour.set(hour.at, hour);
  }
  return { withheld: false, hours: [...byHour.values()].sort((a, b) => a.at - b.at) };
}

export interface AnnouncedAt {
  hour: AnnouncedHour;
  /** The hours of the same source around it: one stream, not two spliced. */
  series: CurrentSeries;
  /** The last change before the hour asked, where there is a rhythm. */
  turnAt: number | null;
}

/**
 * The column of the table a reader looks at for `at`: the nearest hour. Not a
 * value in between, which the app never announced.
 */
export function announcedAt(current: AnnouncedCurrent, at: number): AnnouncedAt | null {
  let hour: AnnouncedHour | null = null;
  for (const h of current.hours) {
    if (Math.abs(h.at - at) > HOUR / 2) continue;
    if (!hour || Math.abs(h.at - at) < Math.abs(hour.at - at)) hour = h;
  }
  if (!hour) return null;
  const { source } = hour;
  const same = current.hours.filter((h) => h.source === source);
  const series: CurrentSeries = {
    times: same.map((h) => h.at),
    speedKn: same.map((h) => h.speedKn),
    directionToDeg: same.map((h) => h.directionToDeg),
  };
  return { hour, series, turnAt: lastRegularTurn(series, at) };
}
