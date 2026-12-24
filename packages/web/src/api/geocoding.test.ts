// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { afterEach, describe, expect, it, vi } from "vitest";
import { searchPlaces } from "./geocoding";
import { setLang } from "../i18n";
import { AVAILABLE_LANGS } from "../i18n/types";

const RAZ = {
  features: [
    {
      properties: { name: "Raz de Sein", osm_key: "waterway", osm_value: "fairway", osm_id: 1, osm_type: "W" },
      geometry: { coordinates: [-4.78, 48.0] },
    },
  ],
};

afterEach(async () => {
  await setLang("fr");
  vi.unstubAllGlobals();
});

describe("searchPlaces", () => {
  // Photon refuses any other language with a 400, and the fallback knows no pass.
  it.each([...AVAILABLE_LANGS])("finds a pass whatever the reader's language (%s)", async (lang) => {
    await setLang(lang);
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: string) => {
        const url = new URL(input);
        if (url.hostname !== "photon.komoot.io") return Response.json({});
        const known = ["default", "de", "en", "fr"].includes(url.searchParams.get("lang") ?? "default");
        return known ? Response.json(RAZ) : new Response("{}", { status: 400 });
      }),
    );
    expect((await searchPlaces("Raz de Sein")).map((p) => p.name)).toEqual(["Raz de Sein"]);
  });
});
