// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { readMix, type CurrentMix } from "./currentMix";

/** One current hour by hour: how fast in knots, and where it goes, in degrees
    true. `null` at an hour nobody knows. */
export interface Flow {
  speedKn: readonly (number | null)[];
  toDeg: readonly (number | null)[];
}

/** The parts of the sum, in the order the card lists them. */
export const CURRENT_PARTS = ["tide", "general", "waves"] as const;
type CurrentPart = (typeof CURRENT_PARTS)[number];

/** The coming hours of the current at a point, as the server sums it. */
export interface CurrentHours {
  /** Instants, in milliseconds. */
  times: readonly number[];
  total: Flow;
  /** What the total is made of, each part with its weight already counted.
      Absent where the server has a tide alone to give. */
  detail?: { mix: CurrentMix; parts: Record<CurrentPart, Flow> };
  /** The other parts would count here, and the server does not have them. */
  tideOnly?: true;
}

function readFlow(speed: unknown, to: unknown, n: number): Flow | null {
  const series = (v: unknown): v is (number | null)[] =>
    Array.isArray(v) && v.length === n && v.every((x) => x === null || (typeof x === "number" && Number.isFinite(x)));
  return series(speed) && series(to) ? { speedKn: speed, toDeg: to } : null;
}

/** A current between two instants, `w` of the way from the first to the
    second, as a vector: `null` when either is unknown. */
export function between(
  [kt0, to0]: readonly [number | null, number | null],
  [kt1, to1]: readonly [number | null, number | null],
  w: number,
): [number, number] | null {
  if (kt0 === null || to0 === null || kt1 === null || to1 === null) return null;
  const rad = Math.PI / 180;
  const east = (1 - w) * kt0 * Math.sin(to0 * rad) + w * kt1 * Math.sin(to1 * rad);
  const north = (1 - w) * kt0 * Math.cos(to0 * rad) + w * kt1 * Math.cos(to1 * rad);
  return [Math.hypot(east, north), (Math.atan2(east, north) / rad + 360) % 360];
}

/** The first hour brought to `now`, between it and the next: at the turn of a
    stream, the hour under way can still show the opposite direction. */
export function fromNow(hours: CurrentHours, now: number): CurrentHours {
  const [first, next] = hours.times;
  const w = (now - first) / (next - first);
  if (!(w > 0 && w < 1)) return hours;
  const moved = ({ speedKn, toDeg }: Flow): Flow => {
    const at = between([speedKn[0], toDeg[0]], [speedKn[1], toDeg[1]], w);
    return at ? { speedKn: [at[0], ...speedKn.slice(1)], toDeg: [at[1], ...toDeg.slice(1)] } : { speedKn, toDeg };
  };
  const { total, detail } = hours;
  return {
    ...hours,
    total: moved(total),
    ...(detail && {
      detail: { ...detail, parts: { tide: moved(detail.parts.tide), general: moved(detail.parts.general), waves: moved(detail.parts.waves) } },
    }),
  };
}

/** Reads an answer of `/marine/marc?parts=1`; `null` when it gives no current. */
export function readCurrentHours(raw: unknown): CurrentHours | null {
  if (typeof raw !== "object" || raw === null) return null;
  const r = raw as Record<string, unknown>;
  const times = Array.isArray(r.times) ? r.times.map((v) => Date.parse(String(v))) : [];
  if (!times.length || times.some(Number.isNaN)) return null;
  const total = readFlow(r.current_speed_kn, r.current_direction_to_deg, times.length);
  if (!total || total.speedKn.every((v) => v === null)) return null;

  const mix = readMix(r.mix);
  const given = (typeof r.parts === "object" && r.parts !== null ? r.parts : {}) as Record<string, Record<string, unknown> | undefined>;
  const [tide, general, waves] = CURRENT_PARTS.map((p) => readFlow(given[p]?.speed_kn, given[p]?.direction_to_deg, times.length));
  const tideOnly = r.tide_only === true && { tideOnly: true as const };
  return { times, total, ...tideOnly, ...(mix && tide && general && waves ? { detail: { mix, parts: { tide, general, waves } } } : {}) };
}
