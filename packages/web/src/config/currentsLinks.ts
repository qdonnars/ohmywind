// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

/** The addresses of the currents pages, and the point they carry. */

import { SESSION_STORAGE_KEYS } from "../storage/keys";
import type { MetricView } from "../types";
import { normalisePath } from "../navigation";

/** The way to a sailor's report, in the card of a point. One switch for the
    whole app: off, the link is not there. Off until the server has somewhere
    to keep the reports (``current_reports`` in ``/healthz``). */
export const CURRENT_REPORT_ENABLED: boolean = false;

const CURRENTS_PATH = "/methodologie/courants";
/** The page's text on how the currents are chosen and calculated, unfolded. */
export const CURRENTS_METHOD_ANCHOR = "methode";
export const CURRENTS_METHOD_HREF = `${CURRENTS_PATH}#${CURRENTS_METHOD_ANCHOR}`;
const REPORT_PATH = "/courants/retour";

export interface CurrentsPoint {
  lat: number;
  lon: number;
}

/** Five decimals, about a metre: the point comes back as it left. */
const pointQuery = ({ lat, lon }: CurrentsPoint) => `lat=${Number(lat.toFixed(5))}&lon=${Number(lon.toFixed(5))}`;

export const currentsHref = (point: CurrentsPoint): string => `${CURRENTS_PATH}?${pointQuery(point)}`;

export const reportHref = (point: CurrentsPoint, name: string): string =>
  `${REPORT_PATH}?${pointQuery(point)}&nom=${encodeURIComponent(name)}`;

/** The point of an address, or null: a missing or absurd one is no point. */
export function parseCurrentsPoint(search: string): CurrentsPoint | null {
  const params = new URLSearchParams(search);
  const [rawLat, rawLon] = [params.get("lat"), params.get("lon")];
  // Number("") and Number(null) are 0, a real place off Ghana.
  if (!rawLat?.trim() || !rawLon?.trim()) return null;
  const [lat, lon] = [Number(rawLat), Number(rawLon)];
  if (!Number.isFinite(lat) || !Number.isFinite(lon) || Math.abs(lat) > 90 || Math.abs(lon) > 180) return null;
  return { lat, lon };
}

const RETURN_KEY = SESSION_STORAGE_KEYS.currentsReturnPath;
const RETURN_VIEW_KEY = SESSION_STORAGE_KEYS.currentsReturnView;
const VIEW_KEY = SESSION_STORAGE_KEYS.exploreView;

/**
 * Called on every in-app navigation (`goTo`): one that leads to the currents
 * page leaves behind where it came from, for its « ← ». The page itself and
 * the report under it are not places to go back to from there.
 */
export function rememberCurrentsReturnPath(href: string): void {
  if (normalisePath(href.split(/[?#]/)[0]) !== CURRENTS_PATH) return;
  const { pathname, search } = window.location;
  if (normalisePath(pathname) === CURRENTS_PATH || pathname.startsWith(REPORT_PATH)) return;
  try {
    sessionStorage.setItem(RETURN_KEY, pathname + search);
    // Left from the currents of a spot: to be told again on each way back, as
    // a forecast opened from the page uses the note up (`keepReturnView`).
    if (sessionStorage.getItem(VIEW_KEY) === "currents") sessionStorage.setItem(RETURN_VIEW_KEY, "currents");
    else sessionStorage.removeItem(RETURN_VIEW_KEY);
  } catch {
    // sessionStorage unavailable: the back link falls back to "/".
  }
}

export function currentsReturnPath(): string {
  try {
    return sessionStorage.getItem(RETURN_KEY) ?? "/";
  } catch {
    return "/";
  }
}


/** The explorer opens on the wind. Leaving its currents for the page about
    them, or coming to a forecast from that page, it opens on the currents
    instead, once: by « ← » as by the system's back. */
export function openExplorerOnCurrents(): void {
  try {
    sessionStorage.setItem(VIEW_KEY, "currents");
  } catch {
    // The explorer opens on the wind, one tap away.
  }
}

/** Called as the currents page opens, a system « back » onto it included: the
    spot it was left from is found on its currents again. */
export function keepReturnView(): void {
  try {
    if (sessionStorage.getItem(RETURN_VIEW_KEY) === "currents") openExplorerOnCurrents();
  } catch {
    // The explorer opens on the wind, one tap away.
  }
}

export function readExplorerView(): MetricView {
  try {
    return sessionStorage.getItem(VIEW_KEY) === "currents" ? "currents" : "wind";
  } catch {
    return "wind";
  }
}

export function clearExplorerView(): void {
  try {
    sessionStorage.removeItem(VIEW_KEY);
  } catch {
    // Nothing was stored either.
  }
}
