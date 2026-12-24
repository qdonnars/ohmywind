// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { complexityNotice, noticeText, passageNotices } from "../notices";
import { nightAlerts } from "../night";
import type { ComplexityScore, ComplexityWarning, Notice, PassageReport } from "../types";

/** What an alert is about, in the order they are read. */
export const ALERT_KINDS = ["wind", "sea", "current", "night", "other"] as const;
export type AlertKind = (typeof ALERT_KINDS)[number];

export interface Alert {
  message: string;
  kind: AlertKind;
  /** Read at once, without unfolding: the plan itself does not hold. */
  urgent?: true;
}

/** The server's complexity warnings carry their kind; its passage warnings
    are sentences, sorted here by what they name. French and English, the
    two languages the backend has spoken. */
function classifyAlert(message: string): AlertKind {
  if (/courant|current/i.test(message)) return "current";
  if (/\bvent|wind|tws|rafale|gust/i.test(message)) return "wind";
  if (/\bmer\b|houle|\bhs\b|vague|\bsea\b|swell|wave/i.test(message)) return "sea";
  return "other";
}

/** The current is stronger than the boat somewhere on the route. */
const OVERPOWERED = "currents.overpowered";

/** What a coded passage warning is about; the sentence decides otherwise. */
const KIND_BY_CODE: Record<string, AlertKind> = {
  "passage.light_wind": "wind",
  "passage.long_route": "other",
  "passage.model_fallback": "other",
  "currents.underestimated": "current",
  "currents.tide_only": "current",
  [OVERPOWERED]: "current",
};

function kindOfNotice(n: Notice): AlertKind {
  return KIND_BY_CODE[n.code] ?? classifyAlert(n.message);
}

/** Chop is a state of the sea: the summary line has four words, not five. */
export function kindOfComplexity(w: ComplexityWarning): AlertKind {
  return w.kind === "chop" ? "sea" : w.kind;
}

/** Sorted by kind, each kind in the order it came in. */
export function byKind<T>(list: T[], kindOf: (item: T) => AlertKind): T[] {
  return [...list].sort((a, b) => ALERT_KINDS.indexOf(kindOf(a)) - ALERT_KINDS.indexOf(kindOf(b)));
}

/** Every alert of a computed passage, in the reader's language: wind, sea,
    current, night when the reader avoids it, then the rest. */
export function alertsOf(passage: PassageReport, complexity: ComplexityScore, avoidNight: boolean): Alert[] {
  const alerts: Alert[] = [
    ...(complexity.warnings ?? []).map((w) => ({
      message: noticeText(complexityNotice(w)),
      kind: kindOfComplexity(w),
    })),
    ...passageNotices(passage).map((n) => ({ message: noticeText(n), kind: kindOfNotice(n), ...(n.code === OVERPOWERED && { urgent: true as const }) })),
    ...(avoidNight ? nightAlerts(passage).map((message) => ({ message, kind: "night" as const })) : []),
  ];
  return byKind(alerts, (a) => a.kind);
}
