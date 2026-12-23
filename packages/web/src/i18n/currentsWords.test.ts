// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { describe, expect, it } from "vitest";
import { currents as de } from "./de/currents";
import { currents as en } from "./en/currents";
import { currents as es } from "./es/currents";
import { currents as fr } from "./fr/currents";
import { currents as it_ } from "./it/currents";

// What the line under the table and the currents page never say.
const BANNED: Record<string, [Record<string, string>, RegExp]> = {
  fr: [fr, /publié|maille|bascule|ratio|\u2014/i],
  en: [en, /published|\bgrid\b|\bmesh\b|\bratio\b|\u2014/i],
  de: [de, /veröffentlicht|gitter|masche|verhältnis|\u2014/i],
  it: [it_, /pubblicat|maglia|\brapporto\b|\u2014/i],
  es: [es, /publicad|malla|\bratio\b|\u2014/i],
};

describe.each(Object.entries(BANNED))("the words of the currents, %s", (_, [dict, banned]) => {
  it("stay plain", () => {
    expect(Object.entries(dict).filter(([, text]) => banned.test(text))).toEqual([]);
  });
});
