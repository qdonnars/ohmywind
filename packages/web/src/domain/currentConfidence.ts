// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

/**
 * How far an announced current can be trusted: its speed on one side, the
 * hours of its strongest and weakest on the other. Where there is room for one
 * gauge only, the weaker of the two speaks (``weakestLevel``).
 *
 * The server decides (``confidence`` in the answers of
 * ``/api/v1/marine/marc``, the same block in ``passes.json``). This module
 * reads the block and nothing more: no level is worked out in the browser, its
 * ``error_pct`` is not shown, and a block it cannot read counts as « not
 * assessed ».
 */

const CONFIDENCE_LEVELS = ["good", "fair", "poor"] as const;
export type ConfidenceLevel = (typeof CONFIDENCE_LEVELS)[number];

export interface CurrentConfidence {
  /** The pass or the measured area the assessment is about. */
  place?: string;
  speed?: {
    level: ConfidenceLevel;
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
    out.speed = { level: speedLevel };
    if ((speed as { under?: unknown }).under === true) out.speed.under = true;
  }
  if (timingLevel) out.timing = { level: timingLevel };
  return out;
}

/** How many of the gauge's three notches a level fills. */
export const CONFIDENCE_NOTCHES: Record<ConfidenceLevel, 1 | 2 | 3> = { good: 3, fair: 2, poor: 1 };

/** The one level of the line under a spot's currents: the weaker of the speed
    and the hours, or the only one assessed. */
export function weakestLevel(confidence: CurrentConfidence | undefined): ConfidenceLevel | null {
  const levels = [confidence?.speed?.level, confidence?.timing?.level];
  return (["poor", "fair", "good"] as const).find((l) => levels.includes(l)) ?? null;
}
