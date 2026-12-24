// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

/**
 * The server's warnings, said in the reader's language.
 *
 * The passage engine speaks French: every warning it raises is a sentence,
 * and until #411 the app showed that sentence whatever the language chosen.
 * The server now sends each one with a code and the values that filled it,
 * and the sentence is composed here from the `plan.notice.*` entries of the
 * dictionaries. The French sentence stays the fallback: for a code this
 * build does not know, and for the caches and servers that predate codes.
 */

import { hasKey, t } from "../i18n";
import { capitalise } from "../domain/datetime";
import { numFixed } from "./format";
import type { ComplexityWarning, Notice, PassageReport } from "./types";

/** A sentence with no code behind it: an older server's, or a cached one. */
export function noticeFromMessage(message: string): Notice {
  return { code: "", params: {}, message };
}

/** The complexity warning's notice; the sentence alone from an older server. */
export function complexityNotice(w: ComplexityWarning): Notice {
  return { code: w.code ?? "", params: w.params ?? {}, message: w.message };
}

/**
 * The passage's warnings as notices: the coded ones when the server sent
 * them, else its sentences. The two lists are one for one, so a length that
 * differs means a body assembled from two servers, and the sentences win.
 */
export function passageNotices(p: PassageReport): Notice[] {
  if (p.notices && p.notices.length === p.warnings.length) return p.notices;
  return p.warnings.map(noticeFromMessage);
}

/** A number as the server writes it: digits, a point, digits. */
const SERVER_NUMBER = /^\d+(?:\.(\d+))?$/;

/** The speed after a zone's name; « kt » from a cached passage. */
const ZONE_SPEED = /(\d+(?:\.\d+)?) k[nt]\b/g;

/** « 1.9 » in the active language (« 1,9 » in French), with the decimals
    the server chose; null for anything that is not a plain number. */
function localNumber(value: string): string | null {
  const m = SERVER_NUMBER.exec(value);
  return m ? numFixed(Number(value), m[1]?.length ?? 0) : null;
}

/**
 * The server formats its values itself, with a point and a hyphen
 * (« 1.9 », « 1.1-1.4 »): right in English, wrong in the four other
 * languages. A value that is a number, or a range of two, is written again
 * with the separator of the active language and an en dash. So is the speed
 * beside a zone's name (« Saint-Malo 2.5 kn »); the rest of a text, a model
 * or a date go through untouched.
 */
export function localiseParams(params: Notice["params"]): Notice["params"] {
  const out: Notice["params"] = {};
  for (const [name, value] of Object.entries(params)) {
    if (typeof value !== "string") {
      out[name] = value;
      continue;
    }
    const bounds = value.split("-").map(localNumber);
    out[name] =
      bounds.length <= 2 && bounds.every((b) => b != null)
        ? bounds.join("–")
        : value.replace(ZONE_SPEED, (_, speed: string) => `${localNumber(speed)} kn`);
  }
  return out;
}

/**
 * The dictionary entry that says the notice. A wind warning has one code and
 * two sentences: the server adds the gusts to its values (`gust_range`) when
 * the forecast has them, and the entry under `.gusts` is then the one with a
 * place for them. A server that sends none, or an older one, gets the other.
 */
function entryFor(n: Notice): string {
  const key = `plan.notice.${n.code}`;
  const withGusts = `${key}.gusts`;
  return n.params.gust_range !== undefined && hasKey(withGusts) ? withGusts : key;
}

/** The notice in the active language, or the server's own sentence, with the
    capital some of the server's sentences lack. */
export function noticeText(n: Notice): string {
  const key = entryFor(n);
  return capitalise(n.code !== "" && hasKey(key) ? t(key, localiseParams(n.params)) : n.message);
}
