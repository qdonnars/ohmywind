// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import type { CurrentSourceId } from "./currentSource";

/** What each part of the current counts for at a point, as the server says it
    (``currents/surface.py``). The web adds nothing up: it shows the weights. */
export interface CurrentMix {
  tide: number;
  general: number;
  waves: number;
  /** Whose general current it is: a regional model in some seas. */
  generalSource: CurrentSourceId;
}

export function readMix(raw: unknown): CurrentMix | undefined {
  if (typeof raw !== "object" || raw === null) return undefined;
  const { tide, general, waves, general_source } = raw as Record<string, unknown>;
  const weight = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v) && v >= 0;
  if (!(weight(tide) && weight(general) && weight(waves))) return undefined;
  return { tide, general, waves, generalSource: general_source === "cmems_med" ? "cmems_med" : "smoc" };
}
