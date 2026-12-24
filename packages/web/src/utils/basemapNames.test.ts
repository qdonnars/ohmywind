// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { describe, expect, it } from "vitest";
import { createExpression } from "@maplibre/maplibre-gl-style-spec";
import { namesIn } from "./basemapNames";

/** The text of every place label in OpenFreeMap's styles (2026-12-24). */
const STYLE_FIELD = [
  "case",
  ["has", "name:nonlatin"],
  ["concat", ["get", "name:latin"], "\n", ["get", "name:nonlatin"]],
  ["coalesce", ["get", "name_en"], ["get", "name"]],
];

function shown(lang: string, properties: Record<string, string>): string {
  const parsed = createExpression(namesIn(STYLE_FIELD, lang), "text-field");
  if (parsed.result === "error") throw new Error(parsed.value[0].message);
  return parsed.value.evaluate({ zoom: 5 }, { type: "Point", properties } as never);
}

describe("the names on the basemap", () => {
  it("are in the reader's language", () => {
    const spain = { name: "España", name_en: "Spain", "name:latin": "España", "name:fr": "Espagne", "name:de": "Spanien" };
    expect(shown("fr", spain)).toBe("Espagne");
    expect(shown("de", spain)).toBe("Spanien");
  });

  it("fall back on the local name, never on the English one", () => {
    expect(shown("it", { name: "Göteborg", name_en: "Gothenburg", "name:latin": "Göteborg" })).toBe("Göteborg");
    expect(shown("fr", { name: "Μέθανα", name_en: "Methana", "name:latin": "Methana", "name:nonlatin": "Μέθανα" })).toBe("Methana\nΜέθανα");
  });

  it("leaves a label that holds no name alone", () => {
    expect(namesIn(["to-string", ["get", "ref"]], "fr")).toBeNull();
  });
});
