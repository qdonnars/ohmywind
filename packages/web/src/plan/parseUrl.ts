// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { t } from "../i18n";
import { MOTOR_MAX_KN, MOTOR_SPEED_MIN_KN } from "../config/polarConfig";
import { toNaiveLocal, toTzAware } from "../domain/datetime";
import { waypointsEqual } from "./lastSimulation";
import { MAX_TRACKS } from "./compare/tracks";
import type { SweepParams } from "./compare/slots";

/**
 * Engine and efficiency carried by a `/plan` link (#534).
 *
 * A link may say how the plan it describes was computed: `motor=<threshold>,
 * <speed>` in knots (under `threshold` kn of boat speed under sail, the boat
 * motors at `speed` kn) and `eff=<efficiency>`, the fraction sent to the API
 * as `efficiency`. Those settings belong to that plan only: they win over
 * the /config preferences while the plan is on screen and are never written
 * to them. A value the page cannot honour is dropped in silence, the plan
 * still opens on the reader's own settings for that field.
 */
export interface LinkSettings {
  motor: { thresholdKn: number; speedKn: number } | null;
  efficiency: number | null;
  /** « Éviter la nuit » for this plan, over the reader's own setting. Absent
      when the link says nothing of it. Changes no figure, unlike the two above. */
  avoidNight?: boolean;
}

/**
 * The comparison a `/plan` link opens on. `wpts` and `departure` stay what is
 * chosen, so a build that knows nothing of `compare` opens the right plan.
 *
 * - `compare=slots&from=<date>&to=<date>&step=<hours>`: « D'autres départs »,
 *   every departure of that sweep;
 * - `compare=tracks&alt=<points>` (repeated, two at most) and optionally
 *   `names=<a>|<b>|<c>`, the names of `wpts` then of each `alt`:
 *   « Un autre itinéraire » at the chosen departure.
 *
 * The connector writes these links, and so does this page while a comparison
 * is on screen. A value that cannot be read drops the comparison, never the
 * plan. Whether the dates still make a sweep is `session/initial.ts`'s call:
 * it depends on the clock.
 */
export type PlanCompare =
  | { axis: "slots"; sweep: SweepParams }
  | {
      axis: "tracks";
      alternatives: { waypoints: [number, number][]; name?: string }[];
      /** The name of the chosen route (`wpts`). */
      name?: string;
    };

export interface ParsedPlanParams {
  waypoints: [number, number][];
  /** Naive local "YYYY-MM-DDTHH:MM", "" when absent or unreadable. A link
      may carry an offset (the connector's do): it is the same instant, said
      on the reader's clock, which is what the page compares slots with. */
  departure: string;
  archetype: string;
  /** Optional map center hint, propagated from the home compass FAB when the
      user had a spot selected. Used only when the plan has no waypoints yet. */
  center: [number, number] | null;
  /** Settings the link carries for this plan, null when it carries none. */
  link: LinkSettings | null;
  /** The comparison the link opens on, null when it opens on the plan. */
  compare: PlanCompare | null;
}

export type ParseResult = ParsedPlanParams | { error: string };

function parseCenter(raw: string | null): [number, number] | null {
  if (!raw) return null;
  const [latStr, lonStr] = raw.split(",");
  const lat = parseFloat(latStr);
  const lon = parseFloat(lonStr);
  if (isNaN(lat) || isNaN(lon)) return null;
  if (lat < -90 || lat > 90 || lon < -180 || lon > 180) return null;
  return [lat, lon];
}

/** A plain decimal ("4", "5.5", "0.85", ".85"), nothing else: `parseFloat`
    would read "4abc" as 4, and `Number` would read "" as 0 and "1e1" as 10. */
function parseDecimal(raw: string): number {
  return /^(\d+(\.\d*)?|\.\d+)$/.test(raw) ? Number(raw) : NaN;
}

/** `motor=<threshold>,<speed>`: both numbers or nothing, within the domain's
    bounds (threshold in ]0 ; 30], speed in [0.5 ; 30], as the API's
    `validate_motor`). Half a motor would plan 100 % sail while the panel
    announced an engine. */
export function parseMotorParam(raw: string | null): LinkSettings["motor"] {
  if (raw === null) return null;
  const parts = raw.split(",");
  if (parts.length !== 2) return null;
  const thresholdKn = parseDecimal(parts[0].trim());
  const speedKn = parseDecimal(parts[1].trim());
  if (!(thresholdKn > 0 && thresholdKn <= MOTOR_MAX_KN)) return null;
  if (!(speedKn >= MOTOR_SPEED_MIN_KN && speedKn <= MOTOR_MAX_KN)) return null;
  return { thresholdKn, speedKn };
}

/** `eff=<efficiency>`: a fraction in ]0 ; 1], the unit of the API field. */
export function parseEffParam(raw: string | null): number | null {
  if (raw === null) return null;
  const eff = parseDecimal(raw.trim());
  return eff > 0 && eff <= 1 ? eff : null;
}

/** `night=0`: the night does not suit, avoid it; `night=1`: it does. */
function parseNightParam(raw: string | null): boolean | undefined {
  if (raw === "0") return true;
  if (raw === "1") return false;
  return undefined;
}

function parseLinkSettings(p: URLSearchParams): LinkSettings | null {
  const motor = parseMotorParam(p.get("motor"));
  const efficiency = parseEffParam(p.get("eff"));
  const avoidNight = parseNightParam(p.get("night"));
  if (motor === null && efficiency === null && avoidNight === undefined) return null;
  return { motor, efficiency, ...(avoidNight !== undefined && { avoidNight }) };
}

/** A date-time of the address, on the reader's clock. "" when unreadable. A
    "+01:00" written without encoding reaches us as " 01:00": read as meant. */
function parseLocalDateTime(raw: string | null): string {
  if (raw === null || !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}/.test(raw)) return "";
  const at = new Date(raw.replace(/ (\d{2}:\d{2})$/, "+$1"));
  return Number.isNaN(at.getTime()) ? "" : toNaiveLocal(at);
}

/** A date-time of this page as an address writes it: with its offset, so the
    link opened on another clock is the same departure. Links written before
    carry none and are still read as the reader's own time. */
function dateTimeParam(local: string): string {
  return local && encodeURIComponent(toTzAware(local));
}

/** "lat,lon;lat,lon…", two points or more. Throws the reader's sentence. */
function parseRoute(raw: string): [number, number][] {
  const parts = raw.split(";").filter(Boolean);
  if (parts.length < 2) throw new TooFewWaypoints(t("plan.url.errors.tooFewWaypoints"));
  return parts.map((wp): [number, number] => {
    const [latStr, lonStr] = wp.split(",");
    const lat = parseFloat(latStr);
    const lon = parseFloat(lonStr);
    if (isNaN(lat) || isNaN(lon)) {
      throw new Error(t("plan.url.errors.invalidWaypoint", { value: wp }));
    }
    if (lat < -90 || lat > 90) {
      throw new Error(t("plan.url.errors.latitudeOutOfRange", { value: lat }));
    }
    if (lon < -180 || lon > 180) {
      throw new Error(t("plan.url.errors.longitudeOutOfRange", { value: lon }));
    }
    return [lat, lon];
  });
}

class TooFewWaypoints extends Error {}

/** The names come from outside and are shown as they are: one line, short. */
const MAX_NAME_LENGTH = 40;

function parseName(raw: string | undefined): string | undefined {
  const name = raw?.replace(/\s+/g, " ").trim().slice(0, MAX_NAME_LENGTH).trim();
  return name || undefined;
}

function parseCompare(p: URLSearchParams, waypoints: [number, number][]): PlanCompare | null {
  const axis = p.get("compare");
  if (axis === "slots") {
    const earliest = parseLocalDateTime(p.get("from"));
    const latest = parseLocalDateTime(p.get("to"));
    // Whole hours, like the server's own step.
    const intervalHours = parseDecimal(p.get("step") ?? "");
    if (!earliest || !latest || !Number.isInteger(intervalHours) || intervalHours < 1) return null;
    return { axis, sweep: { earliest, latest, intervalHours } };
  }
  if (axis === "tracks") {
    const names = (p.get("names") ?? "").split("|");
    const alternatives: { waypoints: [number, number][]; name?: string }[] = [];
    // Each alternative keeps the name of its place in the link, even when
    // the one before it could not be read.
    p.getAll("alt").forEach((raw, i) => {
      if (alternatives.length >= MAX_TRACKS - 1) return;
      let route: [number, number][];
      try {
        route = parseRoute(raw);
      } catch {
        return;
      }
      // The same route twice is one option.
      const known = [waypoints, ...alternatives.map((a) => a.waypoints)];
      if (known.some((r) => waypointsEqual(r, route))) return;
      alternatives.push({ waypoints: route, name: parseName(names[i + 1]) });
    });
    if (alternatives.length === 0) return null;
    return { axis, alternatives, name: parseName(names[0]) };
  }
  return null;
}

export function parsePlanUrl(search: string): ParseResult {
  const p = new URLSearchParams(search);
  const wpts = p.get("wpts");
  const departure = parseLocalDateTime(p.get("departure"));
  const archetype = p.get("archetype") ?? "";
  const center = parseCenter(p.get("center"));
  const link = parseLinkSettings(p);

  // No wpts at all → fresh empty plan (valid, not an error)
  if (!wpts) return { waypoints: [], departure, archetype, center, link, compare: null };

  try {
    const waypoints = parseRoute(wpts);
    return { waypoints, departure, archetype, center, link, compare: parseCompare(p, waypoints) };
  } catch (e) {
    if (e instanceof TooFewWaypoints) return { error: e.message };
    return {
      error: t("plan.url.errors.invalidWaypoints", {
        detail: e instanceof Error ? e.message : String(e),
      }),
    };
  }
}

export function isParsedOk(r: ParseResult): r is ParsedPlanParams {
  return !("error" in r);
}

/** The query tail of the link settings, empty when there are none. Kept on
    every rewrite of the address bar while they apply, so the link the reader
    shares from the page is still the plan they are looking at. */
function linkSettingsQuery(link: LinkSettings | null | undefined): string {
  if (!link) return "";
  let q = "";
  if (link.motor) q += `&motor=${link.motor.thresholdKn},${link.motor.speedKn}`;
  if (link.efficiency !== null) q += `&eff=${link.efficiency}`;
  if (link.avoidNight !== undefined) q += `&night=${link.avoidNight ? 0 : 1}`;
  return q;
}

function routeParam(waypoints: [number, number][]): string {
  return waypoints.map(([lat, lon]) => `${lat.toFixed(5)},${lon.toFixed(5)}`).join(";");
}

export function buildPlanUrl(
  waypoints: [number, number][],
  departure: string,
  archetype: string,
  link: LinkSettings | null = null,
): string {
  return `/plan?wpts=${routeParam(waypoints)}&departure=${dateTimeParam(departure)}&archetype=${encodeURIComponent(archetype)}${linkSettingsQuery(link)}`;
}

const COMPARE_PARAMS = ["compare", "from", "to", "step", "alt", "names"];

/**
 * `planUrl` as the address of what is on screen: the plan, or the comparison
 * open over it. Any comparison `planUrl` already names is replaced; the rest
 * of it is kept as it was written. An address without a route (the planner
 * before its first result) has nothing to compare and is left alone.
 */
export function withCompare(planUrl: string, compare: PlanCompare | null): string {
  const at = planUrl.indexOf("?");
  const path = at === -1 ? planUrl : planUrl.slice(0, at);
  const query = at === -1 ? "" : planUrl.slice(at + 1);
  const kept = query.split("&").filter((p) => p !== "" && !COMPARE_PARAMS.includes(p.split("=")[0]));
  if (compare !== null && kept.some((p) => p.startsWith("wpts="))) {
    kept.push(`compare=${compare.axis}`);
    if (compare.axis === "slots") {
      const { earliest, latest, intervalHours } = compare.sweep;
      kept.push(`from=${dateTimeParam(earliest)}`, `to=${dateTimeParam(latest)}`, `step=${intervalHours}`);
    } else {
      const names = [compare.name, ...compare.alternatives.map((a) => a.name)];
      kept.push(...compare.alternatives.map((a) => `alt=${routeParam(a.waypoints)}`));
      if (names.some(Boolean)) kept.push(`names=${encodeURIComponent(names.map((n) => n ?? "").join("|"))}`);
    }
  }
  return kept.length > 0 ? `${path}?${kept.join("&")}` : path;
}
