// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { formatCoordinates } from "../api/coordinates";
import type { PointAnswer } from "../api/currentsMap";
import type { CurrentsPoint } from "../config/currentsLinks";
import type { CurrentConfidence } from "../domain/currentConfidence";
import type { Pass, ServedSource } from "../domain/currentPasses";
import { currentSourceId, SHOM_REACH_M, sourceResolutionM, type CurrentSourceId } from "../domain/currentSource";
import { t } from "../i18n";
import { numFixed } from "../plan/format";

/** « Confiance, vitesse bonne, horaires moyenne », or null when nothing was
    assessed: what is not assessed is not mentioned. */
export function confidenceInWords(confidence: CurrentConfidence | undefined): string | null {
  const parts: string[] = [];
  if (confidence?.speed) parts.push(t("currents.confidence.ariaSpeed", { level: t(`currents.level.${confidence.speed.level}`) }));
  if (confidence?.timing) parts.push(t("currents.confidence.ariaTiming", { level: t(`currents.level.${confidence.timing.level}`) }));
  return parts.length ? t("currents.confidence.aria", { parts: parts.join(", ") }) : null;
}

const inUnits = (m: number) => (m < 1000 ? `${m}\u00a0m` : `${numFixed(m / 1000, m % 1000 ? 1 : 0)}\u00a0km`);

/** « 250 m », « 1,5 km »; for a point of the SHOM, how near it is. `null` for
    a source we do not know. */
export function resolutionAt(source: string | null | undefined): string | null {
  const m = sourceResolutionM(source);
  if (m) return inUnits(m);
  return currentSourceId(source) === "shom" ? t("currents.resolution.near", { size: inUnits(SHOM_REACH_M) }) : null;
}

/** The same over a whole source: « 250 m à 2 km ». */
export function resolutionRange(source: ServedSource): string | null {
  if (source.id === "shom") return t("currents.resolution.points");
  if (!source.resolutionM) return null;
  const [from, to] = source.resolutionM;
  return from === to ? inUnits(from) : t("currents.resolution.range", { from: inUnits(from), to: inUnits(to) });
}

export type SheetAnswer = PointAnswer | { kind: "loading" };

export interface SheetPoint {
  point: CurrentsPoint;
  /** Its name: the pass, the measured area, or its coordinates. */
  name: string;
  /** Coordinates under a name that is not the point's own. */
  under?: string;
  answer: SheetAnswer;
}

/** What is said of a point: a pass by its name, a point at sea by the area it
    was assessed in, any other by its coordinates. */
export function describePoint(point: CurrentsPoint, pass: Pass | null, answer: SheetAnswer): SheetPoint {
  if (pass) return { point, name: pass.name, answer };
  const coordinates = formatCoordinates(point.lat, point.lon);
  const place = "place" in answer ? answer.place : undefined;
  return place ? { point, name: place, under: coordinates, answer } : { point, name: coordinates, answer };
}

/** The source of a point; `null` when nothing answers there. */
export function answerSource(answer: SheetAnswer): CurrentSourceId | null {
  return "source" in answer && answer.source ? currentSourceId(answer.source) : null;
}

/** What the file of passes says of one, in the shape of the server's answer:
    shown at once, and kept when the server does not answer. */
export function passAnswer(pass: Pass): PointAnswer {
  const source = pass.source ? { source: pass.source } : {};
  if (pass.unknown) return { kind: "unknown", reason: pass.unknown, place: pass.name, ...source };
  return {
    kind: "value",
    place: pass.name,
    ...source,
    ...(pass.confidence ? { confidence: pass.confidence } : {}),
  };
}

/** Where the row of a source is in the page, for the card's way to it. */
export const sourceRowId = (id: CurrentSourceId) => `source-${id}`;
