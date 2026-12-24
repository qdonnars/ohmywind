// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { LOCAL_STORAGE_KEYS } from "../storage/keys";
import { loadLastSpot } from "./lastSpot";

/**
 * Which points are the reader's own position rather than a place they chose.
 *
 * Nothing sent about a place may say where the reader is. The first visit
 * opens the spot on the geolocation (`App.tsx`), so a page that sends the
 * point of a spot asks here first, and rounds it to a kilometre.
 *
 * Two memories: the spot itself carries `located`, which survives a restart
 * with it; and the fixes of this session, never written to the device, for a
 * point put on one's own dot of the map.
 */
const sessionFixes: { lat: number; lon: number }[] = [];
const MAX_FIXES = 20;

/** A point this close to a fix is taken for the fix. */
const SAME_PLACE_M = 200;

export function noteLocatedPoint(lat: number, lon: number): void {
  sessionFixes.push({ lat, lon });
  if (sessionFixes.length > MAX_FIXES) sessionFixes.shift();
}

function metresBetween(aLat: number, aLon: number, bLat: number, bLon: number): number {
  const north = (aLat - bLat) * 111_320;
  const east = (aLon - bLon) * 111_320 * Math.cos((aLat * Math.PI) / 180);
  return Math.hypot(north, east);
}

/** Read loosely: a saved list that does not parse has no located spot in it. */
function savedSpots(): { latitude?: unknown; longitude?: unknown; located?: unknown }[] {
  try {
    const raw: unknown = JSON.parse(localStorage.getItem(LOCAL_STORAGE_KEYS.customSpots) ?? "[]");
    return Array.isArray(raw) ? raw.filter((s) => typeof s === "object" && s !== null) : [];
  } catch {
    return [];
  }
}

/** Whether a point is where the reader is, or was, rather than a chosen place. */
export function isLocatedPoint(lat: number, lon: number): boolean {
  const spots = [loadLastSpot(), ...savedSpots()].flatMap((s) =>
    s?.located === true && typeof s.latitude === "number" && typeof s.longitude === "number"
      ? [{ lat: s.latitude, lon: s.longitude }]
      : [],
  );
  return [...sessionFixes, ...spots].some((p) => metresBetween(p.lat, p.lon, lat, lon) < SAME_PLACE_M);
}

/** The point as it may leave the device: to the kilometre when it is a position. */
export function shareablePoint(lat: number, lon: number): { lat: number; lon: number } {
  const digits = isLocatedPoint(lat, lon) ? 2 : 5;
  return { lat: Number(lat.toFixed(digits)), lon: Number(lon.toFixed(digits)) };
}
