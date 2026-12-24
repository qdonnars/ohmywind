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
import { readConfidence } from "../domain/currentConfidence";
import { fromNow, readCurrentHours, type CurrentHours } from "../domain/currentHours";
import { readPasses, readServedSources, type Pass, type ServedSource } from "../domain/currentPasses";
import { fromOverlay, type OverlayUnknown, type UnknownReason } from "../domain/unknownCurrent";
import { API_BASE } from "./config";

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

/** What we know of a point. */
export type PointAnswer =
  | { kind: "land" }
  | { kind: "unreachable" }
  | { kind: "unknown"; reason: UnknownReason; place?: string; source?: string }
  | {
      kind: "value";
      source?: string;
      place?: string;
      confidence?: CurrentConfidence;
    };

interface Explain {
  answer?: { kind?: string; source?: string; zone?: string | null; reason?: string };
  plan?: { blind_pass?: { name?: string } };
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
  return {
    kind: "value",
    source: answer.source,
    ...(confidence?.place ? { place: confidence.place } : {}),
    ...(confidence ? { confidence } : {}),
  };
}

const HOUR_MS = 3_600_000;
/** Two days: past them, the forecast of the spot takes over. */
const HOURS_SHOWN = 48;

/** The current of the coming hours at a point and its parts, now first, then
    every hour; `null` when the server gives none. */
export async function fetchPointHours(lat: number, lon: number): Promise<CurrentHours | null> {
  const now = Date.now();
  const from = Math.floor(now / HOUR_MS) * HOUR_MS;
  const query = new URLSearchParams({
    lat: lat.toFixed(5),
    lon: lon.toFixed(5),
    start: new Date(from).toISOString(),
    end: new Date(from + (HOURS_SHOWN - 1) * HOUR_MS).toISOString(),
    parts: "1",
  });
  const hours = readCurrentHours(await getJson<unknown>(`${MARC_URL}?${query}`));
  return hours && fromNow(hours, now);
}
