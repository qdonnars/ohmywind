// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

/**
 * The known passes and the sources of the currents page: what the two files
 * ``passes.json`` and ``served_sources.json`` hold, checked on the way in,
 * and the choice of the passes that fit on the map.
 */

import { readConfidence, type CurrentConfidence } from "./currentConfidence";
import { CURRENT_SOURCE_IDS, sourceResolutionM, type CurrentSourceId } from "./currentSource";
import { fromOverlay, type UnknownReason } from "./unknownCurrent";

export interface Pass {
  name: string;
  lat: number;
  lon: number;
  /** The label of the source that answers there. */
  source?: string;
  /** The strongest current we announce there; absent when unknown. Not shown:
      it says which chip stays when several overlap. */
  peakKt?: number;
  unknown?: UnknownReason;
  confidence?: CurrentConfidence;
}

const isNumber = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v);

const list = (body: unknown, key: string): Record<string, unknown>[] => {
  const items = (body as Record<string, unknown> | null | undefined)?.[key];
  return Array.isArray(items) ? items.filter((i) => typeof i === "object" && i !== null) : [];
};

/** An entry that does not read is dropped, never the whole file. */
export function readPasses(body: unknown): Pass[] {
  return list(body, "passes").flatMap((p) => {
    if (typeof p.name !== "string" || !isNumber(p.lat) || !isNumber(p.lon)) return [];
    const unknown = p.unknown ? fromOverlay(p.unknown as { reason?: string }).reason : undefined;
    const confidence = unknown ? undefined : readConfidence(p.confidence);
    return [
      {
        name: p.name,
        lat: p.lat,
        lon: p.lon,
        ...(typeof p.source === "string" ? { source: p.source } : {}),
        ...(isNumber(p.peak_kt) && !unknown ? { peakKt: p.peak_kt } : {}),
        ...(unknown ? { unknown } : {}),
        ...(confidence ? { confidence } : {}),
      },
    ];
  });
}

export const COUNT_LEVELS = ["good", "fair", "poor", "unknown"] as const;

export interface ServedSource {
  id: CurrentSourceId;
  origin: "direct" | "computed";
  /** Places assessed by level; absent when the file does not say. */
  counts?: Record<(typeof COUNT_LEVELS)[number], number>;
  /** Its finest and its coarsest grid, in metres; absent without a grid. */
  resolutionM?: [number, number];
}

/** The sources in the file's order, the widest served first. Without the
    file, the ones we know, and nothing said of what was assessed. */
export function readServedSources(body: unknown): ServedSource[] {
  const read = list(body, "sources").flatMap((s): ServedSource[] => {
    const id = CURRENT_SOURCE_IDS.find((known) => known === s.id);
    if (!id) return [];
    const counts = (s.counts ?? {}) as Record<string, unknown>;
    const labels = Array.isArray(s.labels) ? s.labels.filter((l): l is string => typeof l === "string") : [];
    const pitches = labels.map(sourceResolutionM).filter(isNumber);
    return [
      {
        id,
        origin: s.origin === "direct" ? "direct" : "computed",
        counts: Object.fromEntries(COUNT_LEVELS.map((l) => [l, isNumber(counts[l]) ? counts[l] : 0])) as ServedSource["counts"],
        ...(pitches.length ? { resolutionM: [Math.min(...pitches), Math.max(...pitches)] as [number, number] } : {}),
      },
    ];
  });
  return read.length ? read : CURRENT_SOURCE_IDS.map((id) => ({ id, origin: id === "smoc" ? "direct" : "computed" }));
}

/** A point this close to a known pass is that pass. */
const SAME_PLACE_KM = 0.2;

export function passAt(lat: number, lon: number, passes: readonly Pass[]): Pass | null {
  const kLon = 111 * Math.cos((lat * Math.PI) / 180);
  let best: { pass: Pass; km: number } | null = null;
  for (const pass of passes) {
    const km = Math.hypot((pass.lat - lat) * 111, (pass.lon - lon) * kLon);
    if (km <= SAME_PLACE_KM && (!best || km < best.km)) best = { pass, km };
  }
  return best?.pass ?? null;
}

interface Placed {
  x: number;
  y: number;
}

/** The pass nearest to a touch, within `reach` pixels: it wins over the sea. */
export function nearestWithin<T extends Placed>(at: Placed, items: readonly T[], reach: number): T | null {
  let best: { item: T; d: number } | null = null;
  for (const item of items) {
    const d = Math.hypot(item.x - at.x, item.y - at.y);
    if (d < reach && (!best || d < best.d)) best = { item, d };
  }
  return best?.item ?? null;
}

interface Chip extends Placed {
  width: number;
  height: number;
  selected: boolean;
  peakKt: number;
}

/** The chips that are drawn when several overlap: the selected one, then the
    strongest current. The others come back on zooming in. */
export function visibleChips<T extends Chip>(chips: readonly T[], gap = 2): Set<T> {
  const kept: T[] = [];
  const order = [...chips].sort((a, b) => Number(b.selected) - Number(a.selected) || b.peakKt - a.peakKt);
  for (const c of order) {
    const clear = kept.every(
      (k) => Math.abs(k.x - c.x) >= (k.width + c.width) / 2 + gap || Math.abs(k.y - c.y) >= (k.height + c.height) / 2 + gap,
    );
    if (clear) kept.push(c);
  }
  return new Set(kept);
}
