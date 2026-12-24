// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

interface PlanWaypoint {
  lat: number;
  lon: number;
}

export interface SegmentReport {
  start: PlanWaypoint;
  end: PlanWaypoint;
  distance_nm: number;
  bearing_deg: number;
  start_time: string;
  end_time: string;
  tws_kn: number;
  twd_deg: number;
  twa_deg: number;
  polar_speed_kn: number;
  boat_speed_kn: number;
  duration_h: number;
  hs_m: number | null;
  wave_derate_factor: number;
  current_speed_kn?: number | null;
  current_direction_to_deg?: number | null;
  /** The strongest current met on the segment, read every half mile where a
      tidal atlas answers; `current_speed_kn` is the one at its middle. Null
      or absent elsewhere, and from an older server. */
  current_max_kn?: number | null;
  current_max_direction_to_deg?: number | null;
  /** True when the current was stronger than the boat somewhere on the
      segment: the drawn route cannot be held there, and its duration is
      approximate. Absent from an older server. */
  overpowered?: boolean;
  sog_kn?: number | null;
  current_source?: string | null;
  gust_kn?: number | null;
  wave_period_s?: number | null;
  motor_used?: boolean;
  /** The state of the sea on this segment, as the server decided it: the
      level 1 to 5 of `hs_m` (3 and above is worth a warning), null without
      sea data. The app never bins a wave height into a level itself.
      Absent from an older server, and then nothing is flagged. */
  sea_level?: number | null;
  /** What makes the sea worse than its height says, decided by the server
      too. Absent from an older server. */
  sea_flag?: SeaFlag | null;
}

export type SeaFlag = "wind_against_current" | "chop_short" | "chop_following";

/**
 * A warning as the server codes it. `plan.notice.<code>` is its key in the
 * dictionaries and `params` fill that entry; `message` is the server's own
 * French sentence, shown when the code is one this build does not know (an
 * older app meeting a newer server) or when an older server sent none.
 * The values are display strings or counts; the numbers among them are
 * written again in the reader's language (see `localiseParams`).
 */
export interface Notice {
  code: string;
  params: Record<string, string | number>;
  message: string;
}

/** The height of water at one end of a passage, or why there is none:
    `no_atlas`, `unknown_zone`, `no_healthy_cell`. */
export type PassageTide =
  | {
      height_m: number;
      /** What the height is measured from: chart datum (`ZH`) or the mean
          sea level (`MSL`). */
      datum: "ZH" | "MSL";
      trend: "rising" | "falling";
      /** The largest range of that day there: whether the tide matters. */
      range_m: number;
    }
  | { unknown: string };

/** One end of a passage, as the server reads it off the sun and the tide. */
export interface PassageEnd {
  /** Null when the server says nothing of the tide. */
  tide: PassageTide | null;
  night: boolean;
  /** Null when the sun does not rise, or does not set, that day there. */
  sun: { sunrise: string; sunset: string } | null;
}

export interface PassageReport {
  archetype: string;
  departure_time: string;
  arrival_time: string;
  duration_h: number;
  distance_nm: number;
  efficiency: number;
  model: string;
  segments: SegmentReport[];
  warnings: string[];
  /** `warnings`, one for one, as notices. Absent from an older server. */
  notices?: Notice[];
  /** The tide and the light at the two ends. The server sends them beside
      the passage (`departure_tide`, `arrival_tide`, `sun`, `night`), the
      parser puts them on it: they then follow it into the options, the
      slots and the cache. Absent from an older server or an older cache. */
  ends?: { departure: PassageEnd; arrival: PassageEnd };
}

export interface ComplexityWarning {
  kind: "wind" | "sea" | "current" | "chop";
  level: number;
  message: string;
  affected_segments: number[];
  /** The notice behind `message`; absent from an older server. */
  code?: string;
  params?: Record<string, string | number>;
}

export interface ComplexityScore {
  level: number;
  label: string;
  wind_level: number;
  wind_label: string;
  sea_level: number | null;
  sea_label: string | null;
  tws_max_kn: number;
  hs_max_m: number | null;
  rationale: string;
  warnings?: ComplexityWarning[];
}

/**
 * The route the server planned instead of the one sent, when that one
 * crossed land and the server repaired it (`repair_route`, on by default).
 * `waypoints` is the route planned, a point the server added carrying
 * `by_server`; `changes` says what changed, as coded notices
 * (`plan.notice.route.*`). Absent when the route was planned as sent.
 */
export interface RepairedRoute {
  waypoints: { lat: number; lon: number; by_server?: boolean }[];
  changes: Notice[];
}

export interface PassageResponse {
  passage: PassageReport;
  complexity: ComplexityScore;
  forecast_updated_at: string;
  repaired_route?: RepairedRoute;
}

// ── ETA-driven mode (target arrival, solve for departure) ────────────────────

interface EtaSolveMeta {
  target_arrival: string;       // ISO-8601 UTC
}

export interface PassageByEtaResponse extends PassageResponse {
  eta: EtaSolveMeta;
}

// ── Sweep mode (compare-windows) ─────────────────────────────────────────────

type SailAngle = "pres" | "travers" | "largue" | "portant";

interface ConditionsSummary {
  tws_min_kn: number;
  tws_max_kn: number;
  predominant_sail_angle: SailAngle;
  hs_min_m: number | null;
  hs_max_m: number | null;
}

export interface PassageWindow {
  departure: string;
  arrival: string;
  duration_h: number;
  distance_nm: number;
  complexity: {
    level: number;
    label: string;
    tws_max_kn: number;
    rationale: string;
  };
  conditions_summary: ConditionsSummary;
  warnings: string[];
  /** `warnings` as notices, the passage's then the score's. Absent from an
      older server. */
  notices?: Notice[];
  // Full per-window detail for instant drill-down (no re-fetch). Optional
  // because older HF Space deployments may still serve responses without
  // these fields — frontend must fall back to fetching when missing.
  passage?: PassageReport;
  complexity_full?: ComplexityScore;
}

export interface MultiWindowResponse {
  mode: "multi_window";
  sweep: {
    earliest: string;
    latest: string;
    interval_hours: number;
    window_count: number;
  };
  windows: PassageWindow[];
  meta_warnings: string[];
  /** `meta_warnings` as notices. The parser fills it from the sentences when
      an older server sends none, so it is always there to render. */
  meta_notices: Notice[];
  forecast_updated_at: string;
  /** See `PassageResponse`. */
  repaired_route?: RepairedRoute;
}

export interface Archetype {
  slug: string;
  name: string;
  length_ft: number;
  type: string;
  category: string;
  examples: string[];
  performance_class: string;
}

