// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

/**
 * The numeric bands the app colours and labels by, in one module.
 *
 * They were spread over four files, twice each in one of them: the Beaufort
 * ladder appeared as a table of steps and again as a bare array of maxima in
 * `utils/colors.ts`; the sea, current and tide bands sat inline in
 * `MarineTable.tsx`; the "mer formée" cutoff was written 1.25 in both
 * `aggregateLegs.ts` and the sidebar's leg list, and 1 m on the server. A
 * band edited in one copy and not the other shows up as a cell coloured one
 * way and captioned another. The state of the sea of a passage has since
 * left this module altogether: the server decides it per segment.
 *
 * Colours are deliberately *not* here. The palettes live in `design/tokens.css`
 * as `--ow-w-0..8` (wind) and `--ow-wave-0..5` (sea), which is what makes
 * them theme-aware; this module only maps a value to a level, and hands back
 * the name of the CSS variable that level paints with.
 */

// ── Banding on the printed value ─────────────────────────────────────────────
//
// Every band below is read on the value as the app prints it, not on the
// forecast's raw figure: a cell coloured from 1.52 m and its neighbour from
// 1.48 m both read « 1,5 », and painting them two colours made the same
// number look like two different seas. Wind is printed to the knot, sea,
// current and tide to the tenth.

/** A value to the tenth, as `num1` prints it. */
function tenth(v: number): number {
  return Math.round(v * 10) / 10;
}

// ── Wind, Beaufort ───────────────────────────────────────────────────────────

/**
 * Upper bound in knots of Beaufort levels 0 to 7; anything above is level 8.
 * Nine steps over 0-50 kn, enough for a Mediterranean mistral (35-40 kn).
 */
const BEAUFORT_MAX_KN = [4, 7, 11, 15, 19, 23, 28, 33];

/** Beaufort level, 0 to 8, for a wind speed in knots, read on the speed as
    printed (to the knot): 14,6 kn reads « 15 » and is coloured as 15. */
export function beaufortLevel(knots: number): number {
  const shown = Math.round(knots);
  const i = BEAUFORT_MAX_KN.findIndex((max) => shown < max);
  return i === -1 ? 8 : i;
}

/**
 * True wind speed, in knots, from which a leg's wind figure is inked as a
 * warning. Mirror of the lower bound of the `soutenu` band of the
 * server-side complexity scorer (`_WIND_BANDS`), which is where the MCP
 * starts raising a wind warning: the figure in the list and the sentence in
 * the alerts turn on together.
 */
export const WIND_SUSTAINED_TWS_KN = 15;

/** Lower bound in knots of a Beaufort level: what a scale prints under it. */
export function beaufortLowerBoundKn(level: number): number {
  return level <= 0 ? 0 : BEAUFORT_MAX_KN[Math.min(level, BEAUFORT_MAX_KN.length) - 1];
}

/** Name of the `design/tokens.css` custom property painting a Beaufort level. */
export function windLevelToken(level: number): string {
  return `--ow-w-${level}`;
}

/** The same, ready to drop into a CSS value. */
export function windLevelVar(level: number): string {
  return `var(${windLevelToken(level)})`;
}

/**
 * Softened Beaufort fill: 78 % of the level's colour, 22 % of the page
 * background; level 0 stays whole. It is the one wind scale of every table,
 * bar and track, so a 13 kn step is the same green on the map, in the leg
 * list and in the explore table. Text set on it takes `--ow-cell-text-N`.
 */
export function windSoftVar(level: number): string {
  const pct = level === 0 ? 100 : 78;
  return `color-mix(in oklch, var(${windLevelToken(level)}) ${pct}%, var(--ow-bg-0))`;
}

/** Name of the custom property inking a softened Beaufort fill. */
export function windTextVar(level: number): string {
  return `var(--ow-cell-text-${level})`;
}

/**
 * Spread, in degrees, between the models' wind directions above which they
 * are said to disagree: the explore table then prints the spread in place of
 * the one arrow, and gives each model its own.
 */
export const MODEL_DIRECTION_SPREAD_DEG = 45;

/**
 * Smallest arc, in degrees, that covers every direction: 350° and 10° are
 * 20° apart, not 340°. 0 for fewer than two directions.
 */
export function directionSpreadDeg(directions: number[]): number {
  if (directions.length < 2) return 0;
  const sorted = directions.map((d) => ((d % 360) + 360) % 360).sort((a, b) => a - b);
  // The arc that covers them all is the full circle minus the widest gap
  // between two neighbours, the gap across north included.
  let widest = sorted[0] + 360 - sorted[sorted.length - 1];
  for (let i = 1; i < sorted.length; i++) widest = Math.max(widest, sorted[i] - sorted[i - 1]);
  return 360 - widest;
}

/** Mean of directions on the circle, so 350° and 10° average to 0° and
    not to 180°. Null when there is nothing to average, or when the
    directions cancel out (0° and 180°). */
export function circularMean(degrees: readonly number[]): number | null {
  if (degrees.length === 0) return null;
  let x = 0;
  let y = 0;
  for (const d of degrees) {
    const r = (d * Math.PI) / 180;
    x += Math.cos(r);
    y += Math.sin(r);
  }
  if (Math.abs(x) < 1e-9 && Math.abs(y) < 1e-9) return null;
  const deg = (Math.atan2(y, x) * 180) / Math.PI;
  return (Math.round(deg) + 360) % 360;
}

// ── Sea state ────────────────────────────────────────────────────────────────

/**
 * Sea level, on the server's 1 to 5 scale, from which a leg's sea figure is
 * inked as a warning and named (« Mer formée », « Mer forte », « Mer très
 * forte »). The level itself comes with each segment (`sea_level`): the
 * bands, 1.25, 2.5 and 4 m, are the server's and are not written here.
 */
export const SEA_WARNING_LEVEL = 3;

/**
 * Step of the sea's own ramp, `--ow-wave-0..5`, for a significant wave height
 * in metres. The sea no longer borrows the wind's colours: two quantities
 * painted on one scale read as one. Shared by the explore sea table and the
 * comparison page, so a 1.2 m sea is the same blue on both. Text set on it is
 * `--ow-fg-0` on the first two steps and `--ow-cell-ink` from there, where the
 * ramp turns light.
 */
export function waveLevel(raw: number): 0 | 1 | 2 | 3 | 4 | 5 {
  const hs = tenth(raw);
  if (hs < 0.3) return 0;
  if (hs < 0.6) return 1;
  if (hs < 1.0) return 2;
  if (hs < 1.5) return 3;
  if (hs < 2.5) return 4;
  return 5;
}

/** Ink on the sea ramp: the theme's own under 0.6 m, where the ramp is at its
    quietest, dark from there. Read on the printed height, like the ramp. */
export function waveInk(hs: number): string {
  return waveLevel(hs) < 2 ? "var(--ow-fg-0)" : "var(--ow-cell-ink)";
}

// ── Currents ─────────────────────────────────────────────────────────────────

/**
 * Below this speed a current is noise rather than information, and its pill is
 * hidden. Mirror of `openwind_data.adapters.base`, which is what decides
 * whether the MCP mentions the current on a leg at all. Most Mediterranean
 * passages sit under it, by design.
 */
export const CURRENT_RELEVANCE_THRESHOLD_KN = 0.3;

/**
 * Current speed band in knots. Red (level 8) is reserved for >= 10 kn (Raz
 * Blanchard and Goulet de Brest spring-tide territory) so a typical
 * Mediterranean 0.7 kn does not alarm the reader. The intermediate range is
 * spread so 1-3 kn (Atlantic coastal current) reads visibly hotter than the
 * Mediterranean baseline without reaching extreme colours.
 */
export function currentsLevel(raw: number): number {
  const kn = tenth(raw);
  if (kn < 0.3) return 0;
  if (kn < 1.0) return 1;
  if (kn < 2.0) return 2;
  if (kn < 3.0) return 3;
  if (kn < 4.0) return 4;
  if (kn < 5.0) return 5;
  if (kn < 7.0) return 6;
  if (kn < 10.0) return 7;
  return 8;
}

// ── Tide ─────────────────────────────────────────────────────────────────────

/**
 * Tidal range under which the tide is not worth surfacing, same mirror as
 * `CURRENT_RELEVANCE_THRESHOLD_KN`. The Mediterranean rarely clears it; the
 * Manche clears it by an order of magnitude.
 */
export const TIDE_RANGE_RELEVANCE_THRESHOLD_M = 0.5;

/**
 * Tide band, by magnitude: the height oscillates around zero, so high water
 * and low water deserve to be equally salient. Takes an absolute value.
 */
export function tidesLevel(raw: number): number {
  const absM = tenth(raw);
  if (absM < 0.5) return 1;
  if (absM < 1.5) return 2;
  if (absM < 3.0) return 4;
  if (absM < 5.0) return 6;
  return 8;
}

// Wave period is informational (chop versus swell) rather than a hazard axis:
// a 4 s period at 0.6 m Hs is benign wind chop, not danger. Its row is left
// uncoloured on purpose, so it has no band here.
