// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

/**
 * How far an announced current can be trusted: its speed on one side, the
 * hours of its strongest and weakest on the other, never mixed.
 *
 * The server decides (``confidence`` in the answers of
 * ``/api/v1/marine/marc``, the same block in ``passes.json``). This module
 * reads the block and nothing more: no level is worked out in the browser,
 * and a block it cannot read counts as « not assessed », which shows nothing.
 */

const CONFIDENCE_LEVELS = ["good", "fair", "poor"] as const;
export type ConfidenceLevel = (typeof CONFIDENCE_LEVELS)[number];

export interface CurrentConfidence {
  /** The pass or the measured area the assessment is about. */
  place?: string;
  speed?: {
    level: ConfidenceLevel;
    /** How far off the announced speed may be, in tens of per cent. */
    errorPct?: number;
    /** The error goes beyond `errorPct`: « over 100 % ». */
    errorOver?: true;
    /** Our value is below what was measured or published there. */
    under?: true;
  };
  timing?: { level: ConfidenceLevel };
}

const levelOf = (part: unknown): ConfidenceLevel | null =>
  CONFIDENCE_LEVELS.find((l) => l === (part as { level?: unknown } | null | undefined)?.level) ?? null;

/** The server's block, or `undefined` when nothing in it was assessed. */
export function readConfidence(raw: unknown): CurrentConfidence | undefined {
  if (typeof raw !== "object" || raw === null) return undefined;
  const { place, speed, timing } = raw as Record<string, unknown>;
  const speedLevel = levelOf(speed);
  const timingLevel = levelOf(timing);
  if (!speedLevel && !timingLevel) return undefined;
  const out: CurrentConfidence = {};
  if (typeof place === "string" && place) out.place = place;
  if (speedLevel) {
    const { error_pct: pct, error_over: over, under } = speed as { error_pct?: unknown; error_over?: unknown; under?: unknown };
    out.speed = { level: speedLevel };
    if (typeof pct === "number" && Number.isFinite(pct)) {
      out.speed.errorPct = pct;
      if (over === true) out.speed.errorOver = true;
    }
    if (under === true) out.speed.under = true;
  }
  if (timingLevel) out.timing = { level: timingLevel };
  return out;
}

/** Whether an assessment of the speed answers for the supposed gap of a coarse
    source (``tidal_gap``): it does, unless it found our value under the
    reference. A speed found good is never warned about. */
export const answersForGap = (speed: CurrentConfidence["speed"]): boolean => !!speed && (speed.level === "good" || !speed.under);

/** How many of the gauge's three notches a level fills. */
export const CONFIDENCE_NOTCHES: Record<ConfidenceLevel, 1 | 2 | 3> = { good: 3, fair: 2, poor: 1 };
