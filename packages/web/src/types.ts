// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import type { CurrentConfidence } from "./domain/currentConfidence";
import type { UnknownCurrent } from "./domain/unknownCurrent";

export interface Spot {
  name: string;
  latitude: number;
  longitude: number;
  country?: string;
  admin1?: string;
  /** The point is the reader's own position, taken from the geolocation: what
      leaves the device about it is rounded (config/locatedPoint.ts). */
  located?: true;
}

export interface HourlyData {
  time: string[];
  wind_speed_10m: (number | null)[];
  wind_direction_10m: (number | null)[];
  wind_gusts_10m: (number | null)[];
  weather_code: (number | null)[];
  is_day?: (number | null)[];
}

export interface ModelForecast {
  modelName: string;
  hourly: HourlyData;
  // When set, the slot was originally requested for ``fellBackFrom`` but that
  // model returned no data for this spot (typical: AROME queried at Danish
  // coast). The fetch layer walked the user's full priority order to find a
  // model that does cover, and substituted it. The UI surfaces a small badge
  // so the user understands why an "Ignoré" model appears in their table.
  fellBackFrom?: string;
}

export interface MarineHourly {
  time: string[];
  wave_height_m: (number | null)[];
  wave_period_s: (number | null)[];
  wave_direction_deg: (number | null)[];
  current_speed_kn: (number | null)[];
  current_direction_to_deg: (number | null)[];
  // Tide height in MSL reference (Open-Meteo SMOC). Always populated when SMOC
  // covers the spot. Negative values are normal (water below mean sea level).
  tide_height_m: (number | null)[];
  // Tide height in ZH (Zéro Hydrographique / chart datum) reference. Populated
  // only when MARC PREVIMER covers the spot. Always ≥ 0 by construction (chart
  // datum is the lowest astronomical tide), so it matches what nautical charts,
  // SHOM annuals and tide gauges display.
  tide_height_zh_m?: (number | null)[];
  // Z0 used to convert tide_height_m → tide_height_zh_m
  // (zh = msl - z0_hydro_m). Single scalar per spot. Present only when MARC
  // covers the spot.
  z0_hydro_m?: number;
  // Provenance of the currents: ``"marc_<atlas>_<resolution>"`` (e.g.
  // ``marc_finis_250m``) when MARC overrides, ``"shom_c2d_<atlas>_<zone>"``
  // (e.g. ``shom_c2d_558_morbihan``) when a SHOM Atlas C2D point lies within
  // 500 m. Absent on the plain Open-Meteo path: the web never sees the
  // ``"openmeteo_smoc"`` label, which only the passage engine emits per leg.
  // Named in the line under the currents table (domain/currentSource).
  current_source?: string;
  // Resolution in metres of the MARC atlas used (when MARC is the source).
  // Not populated when SHOM is the source — SHOM C2D resolution varies per
  // cartouche and isn't surfaced at this level.
  marc_resolution_m?: number;
  // Revision of the atlas set the currents were read in, when the server says it.
  // A sailor's report carries it.
  atlas_version?: string;
  // The tidal gap the spot sits in, when its currents come from the global
  // model or a coarse atlas: the small print under the currents table then
  // warns that the values are probably wrong. Absent everywhere else.
  tidal_gap?: { zone: string; kind: "pass" | "mask"; max_spring_kt: number | null };
  // The atlases were asked and did not answer: what is shown is the global
  // model, where a finer source may exist. The tables say so.
  atlas_unreachable?: true;
  // Set where we know that we do not know (domain/unknownCurrent): a
  // documented zone such as the Rance basin, or a pass the source cannot
  // see. The listed fields are blanked and the currents table says why.
  current_unknown?: UnknownCurrent;
  // National tidal coefficient at the start of the displayed window
  // (Brest-anchored, integer in [20, 120]). Surfaced whenever the SHOM
  // registry is loaded on the server side. Null otherwise.
  tide_coefficient?: number | null;
  // The pass next to the spot that its source, fine or coarse, reads far
  // under the published spring current (``ratio``, 0 to 0.6). The values stay
  // on screen and the currents panel gives the published figure. Never set
  // together with ``tidal_gap`` or ``current_unknown``, which say more.
  underestimated?: { zone: string; max_spring_kt: number; ratio: number };
  // How far the current here can be trusted, as the server judged it
  // (domain/currentConfidence). Absent where nothing was assessed, and with
  // a withheld current. Never worked out in the browser.
  confidence?: CurrentConfidence;
}

export type MetricView = "wind" | "waves" | "tides" | "currents";
