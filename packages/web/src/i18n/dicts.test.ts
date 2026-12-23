// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { describe, expect, it } from "vitest";
import { de } from "./de";
import { en } from "./en";
import { es } from "./es";
import { fr } from "./fr";
import { common } from "./fr/common";
import { compare } from "./fr/compare";
import { config } from "./fr/config";
import { explore } from "./fr/explore";
import { panel } from "./fr/panel";
import { plan } from "./fr/plan";
import { press } from "./fr/press";
import { report } from "./fr/report";
import { settings } from "./fr/settings";
import { it as itDict } from "./it";

const placeholders = (s: string) => [...s.matchAll(/\{(\w+)\}/g)].map((m) => m[1]).sort();
const tags = (s: string) => [...s.matchAll(/<(\w+)>/g)].map((m) => m[1]).sort();

const NAMESPACES: Array<[string, Record<string, string>]> = [
  ["common", common],
  ["compare", compare],
  ["config", config],
  ["explore", explore],
  ["plan", plan],
  ["panel", panel],
  ["press", press],
  ["report", report],
  ["settings", settings],
];

/** Every translation, keyed by language, checked against the French reference. */
const TRANSLATIONS: Array<[string, Record<keyof typeof fr, string>]> = [
  ["en", en],
  ["de", de],
  ["it", itDict],
  ["es", es],
];

describe("dictionnaires", () => {
  it.each(TRANSLATIONS)("%s couvre exactement les clés du français", (_lang, d) => {
    expect(Object.keys(d).sort()).toEqual(Object.keys(fr).sort());
  });

  it("aucune valeur vide", () => {
    for (const [, d] of [["fr", fr], ...TRANSLATIONS] as const) {
      for (const [k, v] of Object.entries(d)) expect(v.trim(), k).not.toBe("");
    }
  });

  it.each(TRANSLATIONS)("%s : mêmes paramètres et mêmes balises que le français", (_lang, d) => {
    for (const k of Object.keys(fr) as (keyof typeof fr)[]) {
      expect(placeholders(d[k]), k).toEqual(placeholders(fr[k]));
      expect(tags(d[k]), k).toEqual(tags(fr[k]));
    }
  });

  it("chaque fichier ne porte que son préfixe, donc aucune collision", () => {
    for (const [prefix, d] of NAMESPACES) {
      for (const k of Object.keys(d)) expect(k.startsWith(`${prefix}.`), k).toBe(true);
    }
  });

  it("les drapeaux de mer sont en casse de phrase, hors allemand", () => {
    // « Mer formée », pas « Mer Formée » : une majuscule initiale et c'est
    // tout. L'allemand garde celle de ses noms (« Grobe See »).
    const flags = (d: Record<string, string>) =>
      Object.entries(d).filter(([k]) => k.startsWith("panel.legs.seaFlag."));
    for (const [lang, d] of [["fr", fr], ...TRANSLATIONS] as const) {
      if (lang === "de") continue;
      for (const [k, v] of flags(d)) {
        const [first, ...rest] = v.split(" ");
        expect(first[0], k).toBe(first[0].toUpperCase());
        for (const word of rest) expect(word, `${lang} ${k}`).toBe(word.toLowerCase());
      }
    }
    expect(flags(fr).length).toBeGreaterThan(0);
  });

  it("une mer porte le même nom sur un tronçon et dans une alerte", () => {
    // Un seul vocabulaire par langue : l'alerte du serveur (« Mer formée :
    // Hs … ») s'ouvre sur le mot qui marque le tronçon, pour chaque palier.
    const names = { 3: "roughSea", 4: "heavySea", 5: "veryHeavySea" } as const;
    for (const [lang, d] of [["fr", fr], ...TRANSLATIONS] as const) {
      const dict = d as Record<string, string>;
      for (const [level, key] of Object.entries(names)) {
        const name = dict[`panel.legs.seaFlag.${key}`];
        expect(name, `${lang} ${key}`).toBeTruthy();
        expect(
          dict[`plan.notice.complexity.sea.${level}`].startsWith(`${name}:`) ||
            dict[`plan.notice.complexity.sea.${level}`].startsWith(`${name} :`),
          `${lang} sea.${level}`,
        ).toBe(true);
      }
    }
  });

  it("une clé au pluriel a ses deux formes", () => {
    for (const k of Object.keys(fr)) {
      if (k.endsWith(".one")) expect(fr).toHaveProperty(k.replace(/\.one$/, ".other"));
    }
  });
});
