// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

/**
 * What the page /methodologie/courants reads: the static files of its map,
 * and the server's answer for one point.
 *
 * The files are written with the atlases (``scripts/build_tidal_world_map.py``).
 * A missing or unreadable one is no error: the page does without its passes
 * or its counts.
 */

import type { CurrentConfidence } from "../domain/currentConfidence";
import { answersForGap, readConfidence } from "../domain/currentConfidence";
import { readPasses, readServedSources, type Pass, type ServedSource } from "../domain/currentPasses";
import { fromOverlay, type OverlayUnknown, type UnknownReason } from "../domain/unknownCurrent";
import { API_BASE } from "./config";
import { fetchMarine } from "./marine";

export const CURRENTS_DATA_BASE = `${import.meta.env.BASE_URL}methodologie/tidal/`;

/** The app's host answers a missing file with its own HTML page: it fails to
    read as JSON, and counts as missing. */
async function loadFile(name: string): Promise<unknown> {
  try {
    const resp = await fetch(`${CURRENTS_DATA_BASE}${name}`);
    return resp.ok ? await resp.json() : null;
  } catch {
    return null;
  }
}

export const loadPasses = async (): Promise<Pass[]> => readPasses(await loadFile("passes.json"));
export const loadServedSources = async (): Promise<ServedSource[]> =>
  readServedSources(await loadFile("served_sources.json"));

const MARC_URL = `${API_BASE}/api/v1/marine/marc`;
const TIMEOUT_MS = 12_000;
const HOUR_MS = 3_600_000;
/** Long enough to hold a spring tide, whenever it is asked. */
const TIDE_WINDOW_DAYS = 15;

/** What we know of a point. No value is ever made up: without one, the
    answer says so. */
export type PointAnswer =
  | { kind: "land" }
  | { kind: "unreachable" }
  | { kind: "unknown"; reason: UnknownReason; place?: string; source?: string }
  | {
      kind: "value";
      source?: string;
      /** The strongest current announced, null when nothing gives one. */
      peakKt: number | null;
      /** Over a tide cycle for an atlas; over the forecast's week for the
          global model, whose current is not the tide alone. */
      over: "tide" | "week";
      place?: string;
      confidence?: CurrentConfidence;
      /** A strong current this source is supposed too coarse to see, where no
          assessment of its speed says better: too weak at a pass, as the
          band under the spot's table says it, wrong in a wider zone. */
      doubtful?: "weak" | "wrong";
    };

interface Explain {
  answer?: { kind?: string; source?: string; zone?: string | null; reason?: string; max_tide_kt?: number | null };
  plan?: { blind_pass?: { name?: string }; tidal_gap?: { kind?: string } | null };
  unknown?: OverlayUnknown;
  confidence?: unknown;
}

async function getJson<T>(url: string): Promise<T | null> {
  try {
    const resp = await fetch(url, { signal: AbortSignal.timeout(TIMEOUT_MS) });
    return resp.ok ? ((await resp.json()) as T) : null;
  } catch {
    return null;
  }
}

const highest = (values: readonly (number | null)[] | undefined): number | null => {
  const known = (values ?? []).filter((v): v is number => v != null);
  return known.length ? Math.max(...known) : null;
};

/** The peak of an atlas whose maximum the server does not give (SHOM): the
    highest hour of its own series over a tide cycle. */
async function seriesPeak(at: string): Promise<number | null> {
  // From the top of the hour: two readers of the same point share an answer.
  const start = Math.floor(Date.now() / HOUR_MS) * HOUR_MS;
  const end = start + TIDE_WINDOW_DAYS * 24 * HOUR_MS;
  const iso = (ms: number) => encodeURIComponent(new Date(ms).toISOString());
  const body = await getJson<{ current_speed_kn?: (number | null)[] }>(
    `${MARC_URL}?${at}&start=${iso(start)}&end=${iso(end)}&step_minutes=60`,
  );
  return highest(body?.current_speed_kn);
}

/** The current at a point, as the server decides it (``/explain``): the same
    rules, and the same confidence, as the line under the spot's table. */
export async function fetchPointAnswer(lat: number, lon: number): Promise<PointAnswer> {
  const at = `lat=${lat.toFixed(5)}&lon=${lon.toFixed(5)}`;
  const e = await getJson<Explain>(`${MARC_URL}/explain?${at}`);
  const kind = e?.answer?.kind;
  if (!e || !kind) return { kind: "unreachable" };
  const answer = e.answer!;
  if (kind === "land") return { kind: "land" };

  const told = e.unknown ? fromOverlay(e.unknown) : null;
  if (told?.fields.includes("current") || kind === "unknown") {
    const u = told?.fields.includes("current") ? told : fromOverlay({ zone: answer.zone, reason: answer.reason });
    const source = u.source ?? answer.source;
    return { kind: "unknown", reason: u.reason, ...(u.zone ? { place: u.zone } : {}), ...(source ? { source } : {}) };
  }
  // A pass within 3 km that this source cannot see: the spot shows no value
  // there, neither does this page.
  if (e.plan?.blind_pass) {
    return { kind: "unknown", reason: "unresolved", place: e.plan.blind_pass.name, source: answer.source };
  }

  const confidence = readConfidence(e.confidence);
  const over = kind === "global" ? "week" : "tide";
  const peakKt =
    kind === "global"
      ? highest((await fetchMarine(lat, lon))?.current_speed_kn)
      : (answer.max_tide_kt ?? (await seriesPeak(at)));
  return {
    kind: "value",
    source: answer.source,
    peakKt,
    over,
    ...(confidence?.place ? { place: confidence.place } : {}),
    ...(confidence ? { confidence } : {}),
    ...(e.plan?.tidal_gap && !answersForGap(confidence?.speed) ? { doubtful: e.plan.tidal_gap.kind === "pass" ? "weak" : "wrong" } : {}),
  };
}
