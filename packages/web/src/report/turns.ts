// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

/**
 * When a tidal stream changes, and whether it does so regularly enough to ask
 * a sailor if it was on time.
 *
 * Asked only where the current runs one way, stops, and runs the other way,
 * about four times a day. In some straits it weakens without turning, off
 * some capes it goes round without ever stopping: "the time it changes" means
 * nothing there and the question is not put.
 */

export interface CurrentSeries {
  /** UTC milliseconds, ascending, on the hour. */
  times: number[];
  speedKn: (number | null)[];
  directionToDeg: (number | null)[];
}

const HOUR = 3_600_000;

/** The day either side of the hour asked about is what has to be regular. */
const WINDOW_MS = 26 * HOUR;
/** Two changes in a row are half a tide apart, 6 h 12 on average; an estuary
    or a neap stretches one side at the expense of the other. */
const MIN_GAP_MS = 4 * HOUR;
const MAX_GAP_MS = 8.5 * HOUR;
/** Two tides. Fewer is a coincidence, not a rhythm. */
const MIN_TURNS = 4;
/** Each way, the current must have run at least this much, in knots. */
const MIN_PEAK_KN = 0.3;
/** Above this share of the current across its main axis, it goes round. */
const MAX_ACROSS = 0.5;
/** The announced time is read to ten minutes: the series is hourly. */
const ROUND_MS = 10 * 60_000;

interface Turn {
  at: number;
  /** Strongest the current ran, along its axis, since the turn before. */
  peakBefore: number;
}

/** Every reversal along the main axis of the stream, or null when it has none. */
function reversals(series: CurrentSeries): Turn[] | null {
  const points = series.times.flatMap((at, i) => {
    const kn = series.speedKn[i];
    const deg = series.directionToDeg[i];
    if (kn == null || deg == null) return [];
    const rad = (deg * Math.PI) / 180;
    return [{ at, east: kn * Math.sin(rad), north: kn * Math.cos(rad) }];
  });
  if (points.length < 2) return null;

  let ee = 0;
  let nn = 0;
  let en = 0;
  for (const p of points) {
    ee += p.east * p.east;
    nn += p.north * p.north;
    en += p.east * p.north;
  }
  const axis = 0.5 * Math.atan2(2 * en, ee - nn);
  const spread = Math.hypot((ee - nn) / 2, en);
  const along = (ee + nn) / 2 + spread;
  const across = (ee + nn) / 2 - spread;
  if (along <= 0 || Math.sqrt(Math.max(0, across) / along) > MAX_ACROSS) return null;

  const turns: Turn[] = [];
  let peak = 0;
  let last: { at: number; v: number } | null = null;
  for (const p of points) {
    const v = p.east * Math.cos(axis) + p.north * Math.sin(axis);
    // Exactly zero is neither side: the change is found across it.
    if (v === 0) continue;
    if (last && Math.sign(v) !== Math.sign(last.v)) {
      const at = last.at + ((p.at - last.at) * Math.abs(last.v)) / (Math.abs(last.v) + Math.abs(v));
      turns.push({ at, peakBefore: peak });
      peak = 0;
    }
    peak = Math.max(peak, Math.abs(v));
    last = { at: p.at, v };
  }
  return turns;
}

/**
 * The last change before `at`, to ten minutes, or null when the stream has no
 * regular rhythm around that hour (or the series does not go back to it).
 */
export function lastRegularTurn(series: CurrentSeries, at: number): number | null {
  const near = series.times.map((t) => Math.abs(t - at) <= WINDOW_MS);
  const turns = reversals({
    times: series.times.filter((_, i) => near[i]),
    speedKn: series.speedKn.filter((_, i) => near[i]),
    directionToDeg: series.directionToDeg.filter((_, i) => near[i]),
  });
  if (!turns || turns.length < MIN_TURNS) return null;
  for (let i = 1; i < turns.length; i++) {
    const gap = turns[i].at - turns[i - 1].at;
    if (gap < MIN_GAP_MS || gap > MAX_GAP_MS || turns[i].peakBefore < MIN_PEAK_KN) return null;
  }
  const before = turns.filter((t) => t.at <= at).at(-1);
  if (!before || at - before.at > MAX_GAP_MS) return null;
  return Math.round(before.at / ROUND_MS) * ROUND_MS;
}
