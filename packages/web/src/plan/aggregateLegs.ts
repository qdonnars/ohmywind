// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import type { SeaFlag, SegmentReport } from "./types";
import {
  CURRENT_RELEVANCE_THRESHOLD_KN,
  SEA_WARNING_LEVEL,
  WIND_SUSTAINED_TWS_KN,
} from "../domain/thresholds";
import { COEFF_DEFAULT } from "../config/polarConfig";
import { t } from "../i18n";
import { num1, numRange } from "./format";
import { clockMinutes } from "./displayRounding";

export interface AggregatedLeg {
  // ── Distances & timing (carried from the segment span) ─────────────────────
  distance_nm: number;
  start_time: string;
  end_time: string;

  // ── Wind summary ──────────────────────────────────────────────────────────
  tws_min: number;
  tws_max: number;
  tws_avg_kn: number;
  twa_avg_deg: number; // signed -180..180 like SegmentReport.twa_deg
  twd_avg_deg: number; // 0..360 (true wind direction)
  bearing_avg_deg: number; // 0..360 (boat course, true)
  gust_max_kn: number | null;
  point_of_sail: string;

  // ── Boat speed build-up (all in knots) ────────────────────────────────────
  // Time-weighted means computed per-segment then averaged, so the build-up
  // adds up exactly: polar_after_eff_kn + wave_delta_kn (≤ 0)
  // = boat_speed_kn, and boat_speed_kn + current_delta_kn = target_speed_kn.
  // Weighted by time, not by distance: the mean of the speeds over ground is
  // then the leg's distance over its duration, the speed the reader finds by
  // dividing the two figures on screen. Weighted by distance, a leg of two
  // 6 nm halves at 5,0 and 3,0 kn read 4,0 kn beside 12,0 nm in 3h12, which
  // is 3,75 kn (#532). For a single step both weightings are its own values.
  //
  // The sail speed the server started from before the wave derate, that is
  // boat_speed_kn / wave_derate_factor. Not polar_speed_kn × efficiency: that
  // field is the raw polar read at the direct course, and on a tacking step
  // (course inside the no-go zone) the server sails the optimal-VMG angle
  // instead, so the two differ by the tacking geometry. Deriving the term
  // from the raw polar used to push that difference into the sea term, which
  // then read "+3,0 mer" on a step where no wave correction applied at all.
  polar_after_eff_kn: number;
  // ≤ 0 by construction: what the wave derate took, nothing else. Under
  // engine boat_speed_kn is the motoring speed, the derate did not apply and
  // this is 0: the card shows one motor term.
  wave_delta_kn: number;
  current_delta_kn: number | null; // signed — gain when along, loss when against; null without current data
  boat_speed_kn: number; // STW (polar × efficiency × derate)
  target_speed_kn: number; // SOG when current modelled, else STW — used for duration
  efficiency: number; // passage-wide constant, for display

  // ── Sea state ─────────────────────────────────────────────────────────────
  hs_avg_m: number | null;
  hs_min_m: number | null;
  hs_max_m: number | null;
  tp_avg_s: number | null;
  // Where the sea hits the boat relative to its course: "face", "travers",
  // "arrière", or null if Hs is null. Approximated from TWA (Med swell mostly
  // tracks wind in the absence of distant ocean swell).
  sea_direction: "face" | "travers" | "arrière" | null;
  // The state of the sea as the server decided it, segment by segment (see
  // `SegmentReport.sea_level` and `sea_flag`), carried up to the leg. Nothing
  // here bins a wave height or measures a steepness again: the leg list, the
  // step table, the map and the MCP answer read one decision.
  //
  // Highest level, 1 to 5, among the leg's segments: one hour of formed sea
  // makes a formed leg, as it makes a formed passage in the server's score.
  // Null when the server stamped none (no sea data, or an older server).
  sea_level: number | null;
  // The leg's flag: wind against current if any segment has it, else short
  // chop if any, else following chop (every chop of the leg comes from
  // behind), the rule of the server's own warning.
  sea_flag: SeaFlag | null;
  // Shortest and longest wave period among the segments flagged for chop,
  // null when the leg's flag is not a chop.
  sea_flag_tp_s: [number, number] | null;
  // Strongest current among the segments flagged for wind against current,
  // null when the leg's flag is something else.
  sea_flag_current_kn: number | null;

  // ── Current ───────────────────────────────────────────────────────────────
  current_speed_kn: number | null;
  current_direction_to_deg: number | null;
  // The strongest current met anywhere on it: a race is a mile of a ten-mile
  // leg, and the middle of the leg may lie in quiet water. Never below
  // `current_speed_kn`, equal to it where the server read one place only.
  current_max_kn: number | null;
  // Where the current sets against the course (see `classifyCurrent`).
  current_relative: "portant" | "contraire" | "travers" | null;
  // True when the server withheld the current on at least one segment
  // (``current_source: "unknown"``: a documented zone or a pass its source
  // cannot see). The card then says "unknown" instead of leaving a gap.
  current_unknown: boolean;
  // The strongest current of the segments where it was stronger than the
  // boat (the server's `overpowered`), null when there is none.
  overpowered_kn: number | null;

  // True when more than half of the leg's distance was covered with the
  // engine on (per-segment motor_used aggregated by distance share). Used to
  // override the point-of-sail label with "Moteur" so the user sees at a
  // glance which legs the planner switched away from sailing.
  motor_used: boolean;

  // ── Provenance ────────────────────────────────────────────────────────────
  // Inclusive-exclusive indices into `passage.segments` this summary was
  // built from. A leg spans every server segment between two user waypoints;
  // a step (see `aggregateSteps`) spans exactly one. The map reads it to
  // place the focused step, the panel to list the steps of an open leg.
  segment_range: [number, number];
}

function circularMeanDeg(angles: number[]): number {
  const s = angles.reduce((sum, a) => sum + Math.sin((a * Math.PI) / 180), 0);
  const c = angles.reduce((sum, a) => sum + Math.cos((a * Math.PI) / 180), 0);
  return (((Math.atan2(s, c) * 180) / Math.PI) + 360) % 360;
}

// `minUpwindDeg` is the boat's minimum sailable TWA — below it the direct
// course is in the no-go zone and the planner already bills the leg at the
// tacking speed (`best_vmg_upwind` in passage.py), so the label says so
// instead of a bare "Près" the sailor cannot actually steer. Above the angle
// the boat is genuinely close-hauled. The server tacks from its optimal-VMG
// angle, which sits at or above `minUpwindDeg`, so the qualifier is
// conservative: it never claims tacking where the boat could hold the course.
// Pass 0 to disable the qualifier entirely.
function twaToPointOfSail(twa: number, minUpwindDeg: number): string {
  // twa_deg is signed (-180..180) or unsigned (0..360), normalise to 0-180
  const a = Math.abs(twa) > 180 ? 360 - Math.abs(twa) : Math.abs(twa);
  if (a < minUpwindDeg) return t("panel.legs.pointOfSail.upwindTacking");
  if (a < 50) return t("panel.legs.pointOfSail.upwind");
  if (a < 90) return t("panel.legs.pointOfSail.beamReach");
  if (a < 135) return t("panel.legs.pointOfSail.broadReach");
  return t("panel.legs.pointOfSail.run");
}

export function legDurationLabel(leg: AggregatedLeg): string {
  // Read on the clocks as printed (`fmtClock` cuts the seconds), so a step
  // of « 12:14 → 13:45 » says 1h31, and the legs add up to the total.
  const totalMin = clockMinutes(leg.start_time, leg.end_time) || 0;
  if (totalMin < 60) return t("panel.legs.durationMinutes", { minutes: totalMin });
  const h = Math.floor(totalMin / 60);
  const m = totalMin % 60;
  if (m === 0) return t("panel.legs.durationHours", { hours: h });
  // "1h30" form — compact, no zero-pad on minutes since sailors read "1h05" oddly.
  return `${h}h${m.toString().padStart(2, "0")}`;
}

// Build the leg summary as named cells: duration, allure, wind and sea
// ranges, plus what the server flagged on the leg.
// The units are not in the cells: the column headers say them once.
//
// The sea is not judged here. Its level (formée, forte, très forte) and
// its flags (wind against current, chop, following chop) come stamped on
// each segment by the server, the same decision its own warnings and the MCP
// answer are built from; this function only words them. The wind threshold
// is still a mirror of the server's (see `WIND_SUSTAINED_TWS_KN`).
export interface LegSummaryCells {
  duration: string;
  allure: string;
  /** "6–9", in knots. */
  wind: string;
  /** "0,4–0,6", the Hs range in metres; null without sea data. */
  sea: string | null;
  /** What the wind figure is inked as a warning for (« Vent soutenu »), null
      under the threshold. A number says "strong wind" by itself once it is
      orange: no sentence repeats it. Kept as words for a screen reader. */
  windNote: string | null;
  /** The same for the sea figure (« Mer formée », « Mer forte »). */
  seaNote: string | null;
  // Single optional flag — covers either sea state (Mer formée / Mer
  // forte / Clapot) or wind-against-current. When both fire on a leg, current
  // wins because it's the rarer and more decision-shaping signal. This is
  // what the leg card writes under its figures.
  flag: string | null;
  /** The alert that keeps a chip, under the row and on the map: only what no
      figure of the row can say by its colour, a chop (a height and a period
      together) or a wind against the current. It adds the one number the row
      does not show: « Clapot suiveur · période 4 s », « Vent contre courant ·
      1,8 kn ». Null for a leg whose only flag is the strength of its wind or
      the height of its sea. */
  alert: string | null;
}

// Build the leg summary as a fixed set of named cells so LegRow can render
// them in a CSS grid with stable column positions (each leg's duration sits
// under the previous leg's duration, etc.). Returning a positional string[]
// here used to drift on narrow viewports — the wrapping reordered cells.
export function buildLegSummaryCells(leg: AggregatedLeg): LegSummaryCells {
  const wind = numRange(leg.tws_min, leg.tws_max, 0);
  const sea =
    leg.hs_min_m != null && leg.hs_max_m != null ? numRange(leg.hs_min_m, leg.hs_max_m, 1) : null;

  const seaName = seaLevelName(leg.sea_level);

  // One flag for the leg card, the rarest signal first: a current stronger
  // than the boat, which the drawn route does not survive, a wind against the
  // current, then a sea of level 4 or more (it says more than the chop it
  // may also be), then a chop, then a formed sea.
  let flag: string | null = null;
  let alert: string | null = null;
  if (leg.overpowered_kn != null) {
    flag = t("panel.legs.overpowered");
    alert = t("panel.legs.alert.current", { flag, speed: num1(leg.overpowered_kn) });
  } else if (leg.sea_flag === "wind_against_current") {
    flag = t("panel.legs.seaFlag.windAgainstCurrent");
    alert = t("panel.legs.alert.current", { flag, speed: num1(leg.sea_flag_current_kn ?? 0) });
  } else if (leg.sea_flag != null) {
    // Following chop: uncomfortable, but it does not bump the complexity
    // server-side either. Named rather than hidden, because broaching and
    // accidental gybe risks remain.
    const chop =
      leg.sea_flag === "chop_following"
        ? t("panel.legs.seaFlag.followingChop")
        : t("panel.legs.seaFlag.chop");
    const [tpMin, tpMax] = leg.sea_flag_tp_s ?? [0, 0];
    alert = t("panel.legs.alert.chop", { flag: chop, period: numRange(tpMin, tpMax, 0) });
    flag = (leg.sea_level ?? 0) > SEA_WARNING_LEVEL ? seaName : chop;
  } else {
    flag = seaName;
  }

  // The strength of the wind and the height of the sea are said by their own
  // figures, inked as a warning. Compared as displayed: a 14,6 kn that the
  // row prints « 15 » is orange like any other 15.
  const windNote =
    Math.round(leg.tws_max) >= WIND_SUSTAINED_TWS_KN ? t("panel.legs.windFlag") : null;
  const seaNote = seaName;

  return {
    duration: legDurationLabel(leg),
    // Short allure ("Près" / "Travers" / "Largue" / "Arrière", or the
    // "Près (louvoyage)" qualifier): the two-word form wraps inside its
    // column rather than widening it.
    allure: leg.point_of_sail,
    wind,
    sea,
    windNote,
    seaNote,
    flag,
    alert,
  };
}

/** The name of a sea worth a warning, from the server's level; null under
    `SEA_WARNING_LEVEL` and without a level. A level past the scale reads as
    its top. */
function seaLevelName(level: number | null): string | null {
  if (level == null || level < SEA_WARNING_LEVEL) return null;
  if (level === 3) return t("panel.legs.seaFlag.roughSea");
  if (level === 4) return t("panel.legs.seaFlag.heavySea");
  return t("panel.legs.seaFlag.veryHeavySea");
}

// Inclusive-exclusive segment ranges per user-waypoint leg. Shared between
// the sidebar (drives the click-to-expand list) and the map (drives the
// highlight overlay when a leg is selected).
export function computeLegSegmentRanges(
  segments: { start: { lat: number; lon: number } }[],
  waypoints: [number, number][],
): Array<[number, number]> {
  if (waypoints.length < 2 || segments.length === 0) return [];
  const legStarts: number[] = [0];
  for (let w = 1; w < waypoints.length - 1; w++) {
    const [wlat, wlon] = waypoints[w];
    let best = legStarts[legStarts.length - 1] + 1;
    let bestD = Infinity;
    for (let i = best; i < segments.length; i++) {
      const d = Math.hypot(segments[i].start.lat - wlat, segments[i].start.lon - wlon);
      if (d < bestD) { bestD = d; best = i; }
    }
    legStarts.push(best);
  }
  legStarts.push(segments.length);
  return legStarts.slice(0, -1).map((s, i) => [s, legStarts[i + 1]]);
}

/**
 * Passage-wide index of the step open in the panel, or null when nothing is
 * open. Null too when the step falls past its leg: the reducer drops the
 * step with the leg, so a range and a step that disagree can only be a stale
 * index past a shorter leg, better ignored than drawn on the next leg.
 */
export function focusedSegmentIndex(
  ranges: Array<[number, number]>,
  legIdx: number | null,
  stepIdx: number | null,
): number | null {
  if (legIdx == null || stepIdx == null) return null;
  const range = ranges[legIdx];
  if (!range) return null;
  const idx = range[0] + stepIdx;
  return idx < range[1] ? idx : null;
}

function twaToSeaDirection(twa: number): "face" | "travers" | "arrière" {
  // 3-bucket split (vs 4 for point_of_sail) — sailors call out sea state in
  // coarser terms than sail trim.
  const a = Math.abs(twa) > 180 ? 360 - Math.abs(twa) : Math.abs(twa);
  if (a < 60) return "face";
  if (a < 120) return "travers";
  return "arrière";
}

/**
 * The sail speed the server derated for waves on this segment: its speed
 * through water put back before the derate. Under engine the derate did not
 * apply (the motor speed bypasses it), so the motoring speed comes back as
 * is. A derate the server did not send, or sent outside (0, 1], counts as no
 * derate rather than as a division by nothing.
 */
function sailSpeedBeforeDerate(s: SegmentReport): number {
  if (s.motor_used) return s.boat_speed_kn;
  const derate = s.wave_derate_factor;
  if (!Number.isFinite(derate) || derate <= 0 || derate > 1) return s.boat_speed_kn;
  return s.boat_speed_kn / derate;
}

/**
 * The time each segment takes: its reported duration, or, from a report
 * without one, its distance over the speed the server timed it with.
 */
function segmentHours(s: SegmentReport): number {
  if (Number.isFinite(s.duration_h) && s.duration_h > 0) return s.duration_h;
  const ground = s.sog_kn ?? s.boat_speed_kn;
  return ground > 0 ? s.distance_nm / ground : 0;
}

/** Mean of `pick` over `segs` weighted by time; by distance when no segment
    has a usable time. */
function timeWeightedMean(segs: SegmentReport[]): (pick: (s: SegmentReport) => number) => number {
  const hours = segs.map(segmentHours);
  const total = hours.reduce((a, h) => a + h, 0);
  const weights = total > 0 ? hours : segs.map((s) => s.distance_nm);
  const sum = total > 0 ? total : weights.reduce((a, w) => a + w, 0);
  return (pick) => segs.reduce((acc, seg, i) => acc + pick(seg) * weights[i], 0) / sum;
}

/**
 * How the current sets against the course: with it or against it within 60°,
 * across beyond. Read on its direction, never on what it changes to the
 * speed: a current stronger than the boat sets 25° off the course and still
 * adds less than half of itself, since the boat spends its own speed crabbing.
 */
function classifyCurrent(segs: SegmentReport[]): "portant" | "contraire" | "travers" | null {
  let along = 0;
  let whole = 0;
  for (const s of segs) {
    const to = currentSet(s);
    const kn = strongestCurrent(s);
    if (to == null || kn == null) continue;
    along += kn * s.distance_nm * Math.cos(((to - s.bearing_deg) * Math.PI) / 180);
    whole += kn * s.distance_nm;
  }
  if (whole <= 0) return null;
  // cos(60°), less a hair for the rounding of a current right at 60°.
  if (Math.abs(along) / whole < 0.5 - 1e-9) return "travers";
  return along > 0 ? "portant" : "contraire";
}

/**
 * Summarise one run of consecutive server segments as an `AggregatedLeg`.
 *
 * Distance-weighted means for the conditions, so a long calm segment
 * outweighs a short gusty one; time-weighted means for the speeds, so the
 * build-up adds up and the speed over ground is distance over duration.
 * `range` is only carried through for provenance. Returns null for an empty
 * or zero-length run.
 */
function aggregateSegments(
  segs: SegmentReport[],
  efficiency: number,
  minUpwindDeg: number,
  range: [number, number],
): AggregatedLeg | null {
  if (segs.length === 0) return null;
  const totalDist = segs.reduce((s, seg) => s + seg.distance_nm, 0);
  if (totalDist <= 0) return null;
  const wsum = (pick: (s: SegmentReport) => number): number =>
    segs.reduce((acc, seg) => acc + pick(seg) * seg.distance_nm, 0) / totalDist;

  // Wind aggregates
  const twsVals = segs.map((s) => s.tws_kn);
  const tws_avg_kn = wsum((s) => s.tws_kn);
  const twa_avg_deg = circularMeanDeg(segs.map((s) => s.twa_deg));
  const twd_avg_deg = circularMeanDeg(segs.map((s) => s.twd_deg));
  const bearing_avg_deg = circularMeanDeg(segs.map((s) => s.bearing_deg));
  const gusts = segs.map((s) => s.gust_kn).filter((g): g is number => g != null);
  const gust_max_kn = gusts.length > 0 ? Math.max(...gusts) : null;

  // Speed build-up (per-segment, then time-weighted so the additions stay
  // coherent and the mean over ground is distance over duration).
  const tsum = timeWeightedMean(segs);
  const polar_after_eff_kn = tsum(sailSpeedBeforeDerate);
  const boat_speed_kn = tsum((s) => s.boat_speed_kn);
  const wave_delta_kn = boat_speed_kn - polar_after_eff_kn; // ≤ 0

  // Current — only if every segment in the leg has SOG (avoid mixing)
  const allHaveSog = segs.every((s) => s.sog_kn != null);
  const current_delta_kn = allHaveSog ? tsum((s) => (s.sog_kn as number) - s.boat_speed_kn) : null;
  const target_speed_kn = allHaveSog ? tsum((s) => s.sog_kn as number) : boat_speed_kn;

  // Current speed/direction (max speed for "worst case", circular mean direction)
  const curSpeeds = segs.map((s) => s.current_speed_kn).filter((v): v is number => v != null);
  const current_speed_kn = curSpeeds.length > 0 ? Math.max(...curSpeeds) : null;
  const curPeaks = segs.map(strongestCurrent).filter((v): v is number => v != null);
  const current_max_kn = curPeaks.length > 0 ? Math.max(...curPeaks) : null;
  const curDirs = segs.map(currentSet).filter((v): v is number => v != null);
  const current_direction_to_deg = curDirs.length > 0 ? circularMeanDeg(curDirs) : null;
  const current_relative = current_delta_kn != null
    ? classifyCurrent(segs)
    : null;

  const beaten = segs.filter((s) => s.overpowered).map(strongestCurrent).filter((v): v is number => v != null);
  const overpowered_kn = beaten.length > 0 ? Math.max(...beaten) : null;

  // Sea state
  const hsSegs = segs.filter((s) => s.hs_m != null);
  const hsTotalDist = hsSegs.reduce((s, seg) => s + seg.distance_nm, 0);
  const hs_avg_m = hsTotalDist > 0
    ? hsSegs.reduce((s, seg) => s + (seg.hs_m as number) * seg.distance_nm, 0) / hsTotalDist
    : null;
  const hs_min_m = hsSegs.length > 0 ? Math.min(...hsSegs.map((s) => s.hs_m as number)) : null;
  const hs_max_m = hsSegs.length > 0 ? Math.max(...hsSegs.map((s) => s.hs_m as number)) : null;
  const tpSegs = segs.filter((s) => s.wave_period_s != null);
  const tpTotalDist = tpSegs.reduce((s, seg) => s + seg.distance_nm, 0);
  const tp_avg_s = tpTotalDist > 0
    ? tpSegs.reduce((s, seg) => s + (seg.wave_period_s as number) * seg.distance_nm, 0) / tpTotalDist
    : null;

  // The server's verdict on the sea, carried up from the segments.
  const levels = segs.map((s) => s.sea_level).filter((v): v is number => v != null);
  const sea_level = levels.length > 0 ? Math.max(...levels) : null;
  const flagged = (flag: SeaFlag) => segs.filter((s) => s.sea_flag === flag);
  const wac = flagged("wind_against_current");
  const chop = [...flagged("chop_short"), ...flagged("chop_following")];
  const sea_flag: SeaFlag | null =
    wac.length > 0
      ? "wind_against_current"
      : flagged("chop_short").length > 0
        ? "chop_short"
        : chop.length > 0
          ? "chop_following"
          : null;
  const chopPeriods = chop.map((s) => s.wave_period_s).filter((v): v is number => v != null);
  const sea_flag_tp_s: [number, number] | null =
    sea_flag != null && sea_flag !== "wind_against_current" && chopPeriods.length > 0
      ? [Math.min(...chopPeriods), Math.max(...chopPeriods)]
      : null;
  const wacSpeeds = wac.map(strongestCurrent).filter((v): v is number => v != null);
  const sea_flag_current_kn = wacSpeeds.length > 0 ? Math.max(...wacSpeeds) : null;

  // Motor share. Distance-weighted so a single short motor segment in an
  // otherwise sail-driven leg doesn't flip the whole label. Threshold > 0.5
  // matches the product decision (majoritaire); under that, the leg keeps
  // its sailing allure even if a couple of segments were motored through.
  const motorDist = segs.reduce(
    (acc, s) => acc + (s.motor_used ? s.distance_nm : 0),
    0,
  );
  const motor_used = motorDist / totalDist > 0.5;

  return {
    distance_nm: totalDist,
    start_time: segs[0].start_time,
    end_time: segs[segs.length - 1].end_time,
    tws_min: Math.min(...twsVals),
    tws_max: Math.max(...twsVals),
    tws_avg_kn,
    twa_avg_deg,
    twd_avg_deg,
    bearing_avg_deg,
    gust_max_kn,
    point_of_sail: motor_used
      ? t("panel.legs.pointOfSail.motor")
      : twaToPointOfSail(twa_avg_deg, minUpwindDeg),
    polar_after_eff_kn,
    wave_delta_kn,
    current_delta_kn,
    boat_speed_kn,
    target_speed_kn,
    efficiency,
    hs_avg_m,
    hs_min_m,
    hs_max_m,
    tp_avg_s,
    sea_direction: hs_avg_m == null ? null : twaToSeaDirection(twa_avg_deg),
    sea_level,
    sea_flag,
    sea_flag_tp_s,
    sea_flag_current_kn,
    current_speed_kn,
    current_max_kn,
    current_direction_to_deg,
    current_relative,
    current_unknown: segs.some((s) => s.current_source === "unknown"),
    overpowered_kn,
    motor_used,
    segment_range: range,
  };
}

/**
 * One summary per user-waypoint leg.
 *
 * Empty leg ranges are skipped rather than emitted with garbage: they happen
 * when waypoints have grown beyond the rendered route (a waypoint added past
 * the destination before recomputing), and dereferencing `segs[0]` there used
 * to crash the page.
 */
export function aggregateLegs(
  segments: SegmentReport[],
  waypoints: [number, number][],
  efficiency = COEFF_DEFAULT,
  minUpwindDeg = 0,
): AggregatedLeg[] {
  return computeLegSegmentRanges(segments, waypoints).flatMap(([s, e]) => {
    const leg = aggregateSegments(segments.slice(s, e), efficiency, minUpwindDeg, [s, e]);
    return leg ? [leg] : [];
  });
}

/**
 * The steps of a leg: one `AggregatedLeg` per server segment in `range`, so
 * the panel can show a single sampling point with the exact same shape, and
 * the same code, as the leg average. A step's min and max collapse onto its
 * one value, its "max current" is its current, and so on.
 */
export function aggregateSteps(
  segments: SegmentReport[],
  range: [number, number],
  efficiency: number,
  minUpwindDeg: number,
): AggregatedLeg[] {
  const [s, e] = range;
  const out: AggregatedLeg[] = [];
  for (let i = Math.max(0, s); i < Math.min(e, segments.length); i++) {
    const step = aggregateSegments([segments[i]], efficiency, minUpwindDeg, [i, i + 1]);
    if (step) out.push(step);
  }
  return out;
}

// ── Spread across the steps of a leg ──────────────────────────────────────────
// What the average hides. A leg's compass draws one wind arrow at the mean
// direction; when the steps disagree (a thermal shift, a tide turning
// mid-leg) that arrow points somewhere the wind never blew from. The arcs
// below are what the diagram shades around the mean so the reader can see
// the disagreement instead of trusting a single needle.

/** Narrowest zone drawn: when the steps agree, the force still gets a zone
    this wide around its mean, so every force has one and a steady wind reads
    as a thin wedge rather than as nothing. */
const ARC_MIN_DEG = 12;

export interface LegSpread {
  step_count: number;
  /** Clockwise arc `[from, to]` in true degrees covering every step's wind
      direction, at least `ARC_MIN_DEG` wide around the mean. Null only
      without steps. */
  twd_arc: [number, number] | null;
  /** Same for the set of the current, counting only steps whose current is
      strong enough to be reported at all; null when none is. */
  current_arc: [number, number] | null;
  /** Min and max of the per-step mean wave height, null without sea data. */
  hs_range: [number, number] | null;
  /** From the weakest step to the strongest current met, null without current data. */
  current_speed_range: [number, number] | null;
}

/** Smallest clockwise arc around the circular mean that contains every
    angle, widened to `ARC_MIN_DEG` around the mean when the angles agree.
    Null without angles. */
function arcAround(angles: number[]): [number, number] | null {
  if (angles.length === 0) return null;
  const mean = circularMeanDeg(angles);
  const deltas = angles.map((a) => ((a - mean + 540) % 360) - 180);
  let lo = Math.min(...deltas);
  let hi = Math.max(...deltas);
  if (hi - lo < ARC_MIN_DEG) {
    const centre = (lo + hi) / 2;
    lo = centre - ARC_MIN_DEG / 2;
    hi = centre + ARC_MIN_DEG / 2;
  }
  const norm = (d: number) => ((d % 360) + 360) % 360;
  return [norm(mean + lo), norm(mean + hi)];
}

/** The strongest current of a segment, its only one with an older server. */
function strongestCurrent(s: SegmentReport): number | null {
  if (s.current_speed_kn == null) return null;
  return Math.max(s.current_speed_kn, s.current_max_kn ?? 0);
}

/** How far above the current at the middle of a step the strongest one must
    be to be worth its own figure. */
const CURRENT_PEAK_STEP_KN = 0.5;

/** The strongest current of a step, when it is worth a figure of its own
    beside the one at its middle, as a gust is beside the mean wind. */
export function currentPeakOf(step: AggregatedLeg): number | null {
  if (step.current_speed_kn == null || step.current_max_kn == null) return null;
  return step.current_max_kn - step.current_speed_kn >= CURRENT_PEAK_STEP_KN ? step.current_max_kn : null;
}

/** Where its current sets: at the middle of the segment, or on the race where
    the middle lies in quiet water, whose set is that of an eddy. */
function currentSet(s: SegmentReport): number | null | undefined {
  const quiet = (s.current_speed_kn ?? 0) < CURRENT_RELEVANCE_THRESHOLD_KN;
  return (quiet ? s.current_max_direction_to_deg : null) ?? s.current_direction_to_deg;
}

function minMax(values: number[]): [number, number] | null {
  if (values.length === 0) return null;
  return [Math.min(...values), Math.max(...values)];
}

export function legSpread(steps: AggregatedLeg[]): LegSpread {
  const currentSteps = steps.filter(
    (s) =>
      s.current_direction_to_deg != null &&
      (s.current_max_kn ?? 0) >= CURRENT_RELEVANCE_THRESHOLD_KN,
  );
  return {
    step_count: steps.length,
    twd_arc: arcAround(steps.map((s) => s.twd_avg_deg)),
    current_arc: arcAround(currentSteps.map((s) => s.current_direction_to_deg as number)),
    hs_range: minMax(steps.map((s) => s.hs_avg_m).filter((v): v is number => v != null)),
    current_speed_range: minMax(
      steps.flatMap((s) => [s.current_speed_kn, s.current_max_kn]).filter((v): v is number => v != null),
    ),
  };
}
