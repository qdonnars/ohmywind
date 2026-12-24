// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

/** What each part of the current counts for at a point, as the server says it
    (``currents/surface.py``). The web adds nothing up: it shows the weights. */
export interface CurrentMix {
  tide: number;
  general: number;
  waves: number;
}

export function readMix(raw: unknown): CurrentMix | undefined {
  if (typeof raw !== "object" || raw === null) return undefined;
  const { tide, general, waves } = raw as Record<string, unknown>;
  const weight = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v) && v >= 0;
  return weight(tide) && weight(general) && weight(waves) ? { tide, general, waves } : undefined;
}
