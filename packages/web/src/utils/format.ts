// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import type { TimezoneMode } from "../hooks/useTimezone";
import { parisIsoToUtcMs, parisOffsetMinAt, toNaiveLocal } from "../domain/datetime";

const DAYS_EN = ["SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT"];

// The API is fetched with timezone=Europe/Paris, so timestamps like
// "2026-04-26T14:00" represent 14:00 Paris time (no suffix).
// Boat mode: read hours directly from the string (= Paris time as-is).
// UTC mode: append the Paris UTC offset so Date can convert to UTC.
// Local mode: interpret as-is via Date (current browser local time).
//
// The offset itself is `domain/datetime.ts`'s business: this module used to
// carry a second implementation of it, with its own memo and its own
// daylight-saving edge case.

/**
 * Format the hour for a timeline cell.
 * The iso string is in Paris time (no timezone suffix).
 */
export function formatHour(iso: string, mode: TimezoneMode = "local"): string {
  if (mode === "boat") {
    // Read directly from the string — it's already Paris time
    return String(parseInt(iso.slice(11, 13), 10));
  }
  if (mode === "utc") {
    // The string represents Paris time. To get UTC, subtract the Paris offset.
    const offsetMin = parisOffsetMinAt(iso);
    const parisHour = parseInt(iso.slice(11, 13), 10);
    const parisMin = parseInt(iso.slice(14, 16), 10);
    const totalUTCMin = (parisHour * 60 + parisMin - offsetMin + 1440) % 1440;
    return String(Math.floor(totalUTCMin / 60));
  }
  // local: iso is Paris time without offset — convert Paris→UTC→browser-local
  const offsetMin = parisOffsetMinAt(iso);
  const realUtcMs = new Date(iso + "Z").getTime() - offsetMin * 60000;
  return String(new Date(realUtcMs).getHours());
}

/** The calendar day a cell belongs to, "YYYY-MM-DD", on the clock its hour is
    written in: the day label and the hours under it have to agree. */
export function displayedDay(iso: string, mode: TimezoneMode = "local"): string {
  if (mode === "boat") return iso.slice(0, 10);
  const at = new Date(parisIsoToUtcMs(iso));
  return (mode === "utc" ? at.toISOString() : toNaiveLocal(at)).slice(0, 10);
}

// One formatter per mode, built on first use. The tide chart formats a
// handful of extrema per render, so the cost hardly matters, but the
// constructor is the expensive part of Intl and there is no reason to pay it
// each time. en-GB for the 24-hour clock; the digits are the same everywhere.
const CLOCK_DTF = new Map<TimezoneMode, Intl.DateTimeFormat>();
function clockDtf(mode: TimezoneMode): Intl.DateTimeFormat {
  let f = CLOCK_DTF.get(mode);
  if (!f) {
    f = new Intl.DateTimeFormat("en-GB", {
      timeZone: mode === "boat" ? "Europe/Paris" : mode === "utc" ? "UTC" : undefined,
      hour: "2-digit",
      minute: "2-digit",
      hourCycle: "h23",
    });
    CLOCK_DTF.set(mode, f);
  }
  return f;
}

/**
 * Wall clock "HH:MM" of an instant, in the timezone the mode displays.
 * For the times that fall between two cells of the timeline (a high water
 * at 14:23): `formatHour` reads the hour off the Paris string because the
 * header formats every cell of every render, but here there is an instant,
 * not a cell, and only a few of them.
 */
export function formatHourMinute(utcMs: number, mode: TimezoneMode = "local"): string {
  return clockDtf(mode).format(utcMs);
}

/**
 * The zone the hours of a table are written in, « UTC+1 », in the reader's
 * language: whoever sets them beside a printed tide table needs it.
 */
export function zoneName(utcMs: number, mode: TimezoneMode = "local", locale = "fr-FR"): string {
  const parts = new Intl.DateTimeFormat(locale, {
    timeZone: mode === "boat" ? "Europe/Paris" : mode === "utc" ? "UTC" : undefined,
    hour: "numeric",
    timeZoneName: "short",
  }).formatToParts(utcMs);
  return parts.find((p) => p.type === "timeZoneName")?.value ?? "";
}

/**
 * Format the day header for a timeline column group.
 * Uses boat mode (Paris time from the string) when requested,
 * falls back to local otherwise.
 */
export function formatDayHeader(iso: string, mode: TimezoneMode = "local"): string {
  if (mode === "boat" || mode === "utc") {
    // Derive day directly from the ISO date part (Paris time)
    const [datePart] = iso.split("T");
    const [year, month, day] = datePart.split("-").map(Number);
    const d = new Date(Date.UTC(year, month - 1, day));
    return `${DAYS_EN[d.getUTCDay()]} ${day}`;
  }
  const offsetMin = parisOffsetMinAt(iso);
  const realUtcMs = new Date(iso + "Z").getTime() - offsetMin * 60000;
  const d = new Date(realUtcMs);
  return `${DAYS_EN[d.getDay()]} ${d.getDate()}`;
}
