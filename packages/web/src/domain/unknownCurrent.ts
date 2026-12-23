// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

/**
 * Where we know that we do not know the current, and what to blank there.
 *
 * Two cases, the server's own (``currents/unknown_zones.py`` and the engine's
 * ``_unknown_current_zone``). A documented zone of ``unknownZones.json``, a
 * byte-identical copy of the server's ``unknown_zones.geojson`` (a server test
 * keeps the two equal): the Rance above its tidal power plant, whose level and
 * streams follow EDF's operating orders. And a known pass within 3 km that the
 * source of the spot's currents cannot see. In both, the Open-Meteo baseline
 * is no better than the atlas, so the values are withheld, not fallen back to.
 */
import type { FeatureCollection, Geometry } from "geojson";

import type { MarineHourly } from "../types";
import { blindPassAt, GLOBAL_CURRENT_SOURCE, inGeometry } from "./tidalGaps";
import zonesJson from "./unknownZones.json";

const UNKNOWN_REASONS = ["managed", "unresolved", "too_weak", "non_tidal", "model_edge"] as const;
export type UnknownReason = (typeof UNKNOWN_REASONS)[number];
type WithheldField = "current" | "tide";

export interface UnknownCurrent {
  zone: string;
  reason: UnknownReason;
  fields: WithheldField[];
  /** The label of the source whose value is withheld, when there is one. */
  source?: string;
  /** How strong the current gets there at springs: the one figure the warning
      gives, since « unknown » alone could read as « nothing much ». */
  max_spring_kt?: number;
}

/** ``unknown`` as the server sends it. */
export interface OverlayUnknown {
  zone?: string | null;
  reason?: string;
  fields?: string[];
  source?: string | null;
  max_spring_kt?: number | null;
}

interface ZoneProps {
  id: string;
  name: string;
  reason: UnknownReason;
  fields: WithheldField[];
  source: string;
}

const ZONES = zonesJson as unknown as FeatureCollection<Geometry, ZoneProps>;

/** The documented zone a point falls in. Synchronous: the file is a few polygons. */
export function unknownZoneAt(lat: number, lon: number): UnknownCurrent | null {
  for (const f of ZONES.features) {
    if (inGeometry(lon, lat, f.geometry)) {
      return { zone: f.properties.name, reason: f.properties.reason, fields: f.properties.fields };
    }
  }
  return null;
}

/** The zone, or else the blind pass, that makes the currents of a spot unknown. */
export async function unknownCurrentAt(
  lat: number,
  lon: number,
  data: Pick<MarineHourly, "current_source" | "marc_resolution_m">,
): Promise<UnknownCurrent | null> {
  const zone = unknownZoneAt(lat, lon);
  if (zone) return zone;
  const source = data.current_source ?? GLOBAL_CURRENT_SOURCE;
  const blind = await blindPassAt(lat, lon, source, data.marc_resolution_m);
  if (!blind) return null;
  return {
    zone: blind.zone,
    reason: "unresolved",
    fields: ["current"],
    source,
    ...(blind.maxSpringKt != null ? { max_spring_kt: blind.maxSpringKt } : {}),
  };
}

/** The server's own "unknown" (overlay ``unknown``), in the shape the screens read:
    a documented zone, a pass whose source sees too little of its current
    (``too_weak``), or dead water of a coastal atlas (``model_edge``, no zone). */
export function fromOverlay(u: OverlayUnknown): UnknownCurrent {
  const reason = UNKNOWN_REASONS.find((r) => r === u.reason) ?? "model_edge";
  const fields = (u.fields ?? ["current"]).filter((f): f is WithheldField => f === "current" || f === "tide");
  return {
    zone: u.zone ?? "",
    reason,
    fields: fields.length ? fields : ["current"],
    ...(u.source ? { source: u.source } : {}),
    ...(u.max_spring_kt != null ? { max_spring_kt: u.max_spring_kt } : {}),
  };
}

/** The series with what `unknown` lists blanked, and the mark the screens read. */
export function withhold(data: MarineHourly, unknown: UnknownCurrent): MarineHourly {
  const blank = (arr: (number | null)[]) => arr.map(() => null);
  const noCurrent = unknown.fields.includes("current");
  const noTide = unknown.fields.includes("tide");
  return {
    ...data,
    current_speed_kn: noCurrent ? blank(data.current_speed_kn) : data.current_speed_kn,
    current_direction_to_deg: noCurrent ? blank(data.current_direction_to_deg) : data.current_direction_to_deg,
    tide_height_m: noTide ? blank(data.tide_height_m) : data.tide_height_m,
    tide_height_zh_m: noTide && data.tide_height_zh_m ? blank(data.tide_height_zh_m) : data.tide_height_zh_m,
    current_source: noCurrent ? "unknown" : data.current_source,
    // A height withheld alone says nothing against the current.
    tidal_gap: noCurrent ? undefined : data.tidal_gap,
    underestimated: noCurrent ? undefined : data.underestimated,
    // Nothing is announced: there is nothing to trust or not.
    confidence: noCurrent ? undefined : data.confidence,
    current_unknown: noCurrent ? unknown : data.current_unknown,
  };
}
