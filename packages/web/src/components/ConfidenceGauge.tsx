// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { CONFIDENCE_NOTCHES, type ConfidenceLevel } from "../domain/currentConfidence";

/**
 * Three notches, filled from the left: three for good, two, one. In ink,
 * never in a speed colour, and read by the count, not by the hue. Silent for
 * a screen reader: whoever draws it says the level in words.
 */
export function ConfidenceGauge({ level, size = "line" }: { level: ConfidenceLevel; size?: "line" | "sheet" }) {
  const filled = CONFIDENCE_NOTCHES[level];
  return (
    <span className={`ow-gauge ow-gauge-${size}`} aria-hidden="true">
      {[1, 2, 3].map((n) => (
        <i key={n} className={n <= filled ? "is-on" : undefined} />
      ))}
    </span>
  );
}
