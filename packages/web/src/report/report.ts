// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { isLocatedPoint, shareablePoint } from "../config/locatedPoint";
import type { Lang } from "../i18n";
import { APP_VERSION } from "../utils/version";
import type { AnnouncedAt } from "./announced";

/**
 * A report, as it leaves the device. Everything that leaves is written here:
 * the answers, the place, the hour, what the app announced around it, the
 * version and the language of the app. The server refuses any other field.
 */

export type Compared = "as_announced" | "weaker" | "stronger" | "opposite";
export type Seen = "almost_none" | "some" | "strong";
export type Toward = "N" | "NE" | "E" | "SE" | "S" | "SW" | "W" | "NW";
export type Turn = "on_time" | "earlier" | "later";
export type TurnGap = "under_1h" | "over_1h";
export type Method = "log_and_gps" | "by_eye" | "at_anchor";

/** What the form holds, all of it optional while it is filled in. */
export interface Answers {
  current?: Compared;
  seen?: Seen;
  toward?: Toward;
  turn?: Turn;
  turnGap?: TurnGap;
  method?: Method;
  speed?: string;
  note?: string;
}

export interface CurrentReport {
  v: 1;
  number: string;
  lat: number;
  lon: number;
  at: string;
  answers: Record<string, string | number>;
  announced: Record<string, string | number | null> | null;
  series: { start: string; speed_kn: (number | null)[]; direction_to_deg: (number | null)[] } | null;
  app_version: string;
  lang: Lang;
}

export const NOTE_MAX_CHARS = 500;
const SPEED_MAX_KN = 20;
const HOUR = 3_600_000;
const SPAN_MS = 6 * HOUR;

// No 0, O, 1, I or L: the number is read aloud and copied by hand.
const ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ";

/** A number like 7K2-QF4, at random: it says nothing of who drew it. */
export function drawReportNumber(): string {
  let out = "";
  while (out.length < 6) {
    const [byte] = crypto.getRandomValues(new Uint8Array(1));
    // Past the last whole multiple, some letters would come up more often.
    if (byte < 256 - (256 % ALPHABET.length)) out += ALPHABET[byte % ALPHABET.length];
  }
  return `${out.slice(0, 3)}-${out.slice(3)}`;
}

/** "2,5" or "2.5" as knots, null when it is no speed. */
export function parseSpeed(text: string): number | null {
  const trimmed = text.trim().replace(",", ".");
  if (!/^\d{1,2}(\.\d*)?$/.test(trimmed)) return null;
  const value = Number(trimmed);
  return value <= SPEED_MAX_KN ? Math.round(value * 10) / 10 : null;
}

/** Whether there is anything to send: something said of the current itself. */
export function canSend(answers: Answers, announced: AnnouncedAt | null): boolean {
  if (!announced) return answers.seen != null;
  return answers.current != null || (announced.turnAt != null && answers.turn != null);
}

const iso = (ms: number) => new Date(ms).toISOString().replace(".000Z", "Z");
const round = (v: number, digits: number) => Number(v.toFixed(digits));

function answersOf(answers: Answers, announced: AnnouncedAt | null): CurrentReport["answers"] {
  const out: CurrentReport["answers"] = {};
  // Only what the questions on screen asked: the hour may have moved from a
  // place with an announced value to one without after an answer was given.
  if (announced) {
    if (answers.current) out.current = answers.current;
    if (announced.turnAt != null && answers.turn) {
      out.turn = answers.turn;
      if (answers.turn !== "on_time" && answers.turnGap) out.turn_gap = answers.turnGap;
    }
  } else {
    if (answers.seen) out.seen = answers.seen;
    if (answers.seen !== "almost_none" && answers.toward) out.toward = answers.toward;
  }
  if (answers.method) out.method = answers.method;
  const speed = parseSpeed(answers.speed ?? "");
  if (speed != null) out.speed_kn = speed;
  const note = answers.note?.trim().slice(0, NOTE_MAX_CHARS);
  if (note) out.note = note;
  return out;
}

function seriesAround({ series }: AnnouncedAt, at: number): CurrentReport["series"] {
  const kept = series.times.flatMap((t, i) => (Math.abs(t - at) <= SPAN_MS ? [i] : []));
  if (kept.length === 0) return null;
  const start = series.times[kept[0]];
  const steps = (series.times[kept.at(-1)!] - start) / HOUR + 1;
  // One value per hour, a hole where the series has one.
  const speed = new Array<number | null>(steps).fill(null);
  const direction = new Array<number | null>(steps).fill(null);
  for (const i of kept) {
    const slot = (series.times[i] - start) / HOUR;
    const kn = series.speedKn[i];
    const deg = series.directionToDeg[i];
    speed[slot] = kn == null ? null : round(kn, 2);
    direction[slot] = deg == null ? null : Math.round(deg);
  }
  return { start: iso(start), speed_kn: speed, direction_to_deg: direction };
}

export function buildReport(input: {
  number: string;
  lat: number;
  lon: number;
  at: number;
  answers: Answers;
  announced: AnnouncedAt | null;
  lang: Lang;
}): CurrentReport {
  const { number, at, answers, announced, lang } = input;
  return {
    v: 1,
    number,
    ...shareablePoint(input.lat, input.lon),
    at: iso(at),
    answers: answersOf(answers, announced),
    announced: announced && {
      speed_kn: round(announced.hour.speedKn, 2),
      direction_to_deg: Math.round(announced.hour.directionToDeg),
      source: announced.hour.source,
      atlas_version: announced.hour.atlasVersion,
      loaded_at: iso(Math.floor(announced.hour.loadedAt / 1000) * 1000),
      origin: announced.hour.origin,
      turn_at: announced.turnAt == null ? null : iso(announced.turnAt),
    },
    // Thirteen hours of a 250 m cell would point back at the exact place the
    // rounding just hid.
    series: announced && !isLocatedPoint(input.lat, input.lon) ? seriesAround(announced, at) : null,
    app_version: APP_VERSION,
    lang,
  };
}
