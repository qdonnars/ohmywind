// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { afterEach, describe, expect, it } from "vitest";
import { setLang } from "../i18n";
import { fmtClock } from "../domain/datetime";
import { alertsOf } from "./sidebar/alerts";
import { localiseParams, noticeText, passageNotices } from "./notices";
import type { ComplexityScore, PassageReport } from "./types";

const LIGHT_WIND = {
  code: "passage.light_wind",
  params: { min_speed_kn: "2.6" },
  message: "vent faible : vitesse mini 2.6 kn, passage très lent",
};

function passage(over: Partial<PassageReport> = {}): PassageReport {
  return {
    archetype: "cruiser_30ft",
    departure_time: "2026-09-18T06:00:00+00:00",
    arrival_time: "2026-09-18T12:00:00+00:00",
    duration_h: 6,
    distance_nm: 30,
    efficiency: 0.75,
    model: "arome",
    segments: [],
    warnings: [LIGHT_WIND.message],
    notices: [LIGHT_WIND],
    ...over,
  };
}

function complexity(over: Partial<ComplexityScore> = {}): ComplexityScore {
  return {
    level: 3,
    label: "soutenu",
    wind_level: 3,
    wind_label: "soutenu",
    sea_level: 3,
    sea_label: "agitée",
    tws_max_kn: 18,
    hs_max_m: 1.5,
    rationale: "",
    ...over,
  };
}

describe("noticeText", () => {
  afterEach(async () => {
    await setLang("fr");
  });

  it("says a coded warning in the active language, with the server's values", async () => {
    expect(noticeText(LIGHT_WIND)).toBe("Vent faible : vitesse mini 2,6 kn, passage très lent");
    await setLang("en");
    expect(noticeText(LIGHT_WIND)).toBe("Light wind: minimum speed 2.6 kn, a very slow passage");
  });

  it("falls back to the server's sentence for a code it does not know", async () => {
    await setLang("en");
    const newer = { code: "passage.something_new", params: {}, message: "phrase du serveur" };
    expect(noticeText(newer)).toBe("Phrase du serveur");
    expect(noticeText({ code: "", params: {}, message: "sans code" })).toBe("Sans code");
  });
});

describe("the speed beside a zone's name", () => {
  it("wears the reader's separator and the app's unit, whichever server wrote it", () => {
    const zones = (value: string) => localiseParams({ zones: value, count: 1 });
    expect(zones("Saint-Malo (entrée du port) 2.5 kn")).toEqual({ zones: "Saint-Malo (entrée du port) 2,5 kn", count: 1 });
    expect(zones("Dorus Mor 8 kt, Kyle Rhea 7.5 kt")).toEqual({ zones: "Dorus Mor 8 kn, Kyle Rhea 7,5 kn", count: 1 });
  });
});

describe("a plan saved before a warning was withdrawn", () => {
  it("still opens, with the sentence it was saved with", () => {
    const message = "courants de marée probablement forts (Raz de Sein 6 kt) et mal vus par nos sources";
    const old = { code: "currents.tidal_gap", params: { zones: "Raz de Sein 6 kt", count: 1 }, message };
    const saved = passage({ warnings: [message], notices: [old] });
    expect(alertsOf(saved, complexity(), false)).toEqual([{ message: `C${message.slice(1)}`, kind: "current" }]);
  });
});

describe("the gusts in a wind warning", () => {
  afterEach(async () => {
    await setLang("fr");
  });

  const wind = (params: Record<string, string>) => ({
    code: "complexity.wind.4",
    params: { tws_range: "20-22", nm: "9", ...params },
    message: "phrase du serveur",
  });

  it("states them when the server sent them, in the five languages", async () => {
    const said: Record<string, string> = {};
    for (const lang of ["fr", "en", "de", "it", "es"] as const) {
      await setLang(lang);
      said[lang] = noticeText(wind({ gust_range: "25-27" }));
    }
    expect(said).toEqual({
      fr: "Vent fort : TWS 20–22 kn, rafales 25–27 kn sur 9 nm",
      en: "Strong wind: TWS 20–22 kn, gusts 25–27 kn over 9 nm",
      de: "Starker Wind: TWS 20–22 kn, Böen 25–27 kn auf 9 nm",
      it: "Vento forte: TWS 20–22 kn, raffiche 25–27 kn su 9 nm",
      es: "Viento fuerte: TWS 20–22 kn, rachas 25–27 kn en 9 nm",
    });
  });

  it("keeps the plain sentence without them: an older server, a model with no gusts", async () => {
    for (const lang of ["fr", "en", "de", "it", "es"] as const) {
      await setLang(lang);
      expect(noticeText(wind({}))).not.toMatch(/[{}]|rafales|gusts|Böen|raffiche|rachas/);
    }
  });

  it("ignores a value its entry has no place for, as a build older than the server does", async () => {
    // What the builds before the gusts do with `gust_range`: the entry of the
    // code, in the reader's language, and the extra value goes unsaid.
    await setLang("en");
    const sea = { code: "complexity.sea.3", params: { hs_range: "1.5", nm: "9", gust_range: "27" }, message: "" };
    expect(noticeText(sea)).toBe("Moderate sea: Hs 1.5 m over 9 nm");
  });

  it("says strong gusts in the five languages", async () => {
    const n = { code: "strong_gust", params: { gust_range: "34-38", nm: "8" }, message: "phrase du serveur" };
    for (const lang of ["fr", "en", "de", "it", "es"] as const) {
      await setLang(lang);
      expect(noticeText(n)).toMatch(/^.+ ?: 34–38 kn .+ 8 nm$/);
    }
  });
});

describe("localiseParams", () => {
  afterEach(async () => {
    await setLang("fr");
  });

  it("writes the server's numbers with the separator of the language", async () => {
    expect(localiseParams({ min_speed_kn: "1.9" })).toEqual({ min_speed_kn: "1,9" });
    await setLang("en");
    expect(localiseParams({ min_speed_kn: "1.9" })).toEqual({ min_speed_kn: "1.9" });
  });

  it("writes each bound of a range, joined by an en dash", async () => {
    expect(localiseParams({ hs_range: "1.1-1.4", tws_range: "25-30", nm: "14" })).toEqual({
      hs_range: "1,1–1,4",
      tws_range: "25–30",
      nm: "14",
    });
    await setLang("en");
    expect(localiseParams({ hs_range: "1.1-1.4" })).toEqual({ hs_range: "1.1–1.4" });
  });

  it("keeps the decimals the server chose", () => {
    expect(localiseParams({ hs_range: "1.0-2.0" })).toEqual({ hs_range: "1,0–2,0" });
  });

  it("leaves counts, names and dates alone", () => {
    const params = {
      count: 3,
      zones: "Raz de Sein, Fromveur",
      model: "meteofrance_arome_france_hd",
      target_eta: "2026-09-18T12:00:00+00:00",
      others: "icon-eu",
    };
    expect(localiseParams(params)).toEqual(params);
  });
});

describe("passageNotices", () => {
  it("uses the sentences when the server sent no notices, or not one per warning", () => {
    expect(passageNotices(passage({ notices: undefined }))).toEqual([
      { code: "", params: {}, message: LIGHT_WIND.message },
    ]);
    expect(passageNotices(passage({ notices: [] }))).toEqual([
      { code: "", params: {}, message: LIGHT_WIND.message },
    ]);
    expect(passageNotices(passage())).toEqual([LIGHT_WIND]);
  });
});

describe("alertsOf", () => {
  afterEach(async () => {
    await setLang("fr");
  });

  it("lists the score's warnings and the engine's, each translated, wind before sea", async () => {
    await setLang("de");
    const alerts = alertsOf(
      passage(),
      complexity({
        warnings: [
          {
            kind: "sea",
            level: 3,
            message: "Mer agitée : Hs 1.2-1.9 m sur 15 nm",
            affected_segments: [0],
            code: "complexity.sea.3",
            params: { hs_range: "1.2-1.9", nm: "15" },
          },
          {
            kind: "chop",
            level: 3,
            message: "Clapot suiveur : Hs 0.9 m à Tp 4 s sur 8 nm",
            affected_segments: [1],
            code: "complexity.chop_following",
            params: { hs_range: "0.9", tp_range: "4", nm: "8" },
          },
        ],
      }),
      false,
    );
    expect(alerts).toEqual([
      { kind: "wind", message: "Schwacher Wind: Mindestgeschwindigkeit 2,6 kn, sehr langsame Passage" },
      { kind: "sea", message: "Mäßig bewegte See: Hs 1,2–1,9 m auf 15 nm" },
      { kind: "sea", message: "Mitlaufende Kabbelsee: Hs 0,9 m bei Tp 4 s auf 8 nm" },
    ]);
  });

  it("still shows an older server's sentences, classified by their words", () => {
    const alerts = alertsOf(
      passage({ notices: undefined, warnings: ["vent faible : vitesse mini 2.6 kn, passage très lent"] }),
      complexity({
        warnings: [{ kind: "wind", level: 3, message: "Vent soutenu : TWS 18 kn sur 5 nm", affected_segments: [0] }],
      }),
      false,
    );
    expect(alerts).toEqual([
      { kind: "wind", message: "Vent soutenu : TWS 18 kn sur 5 nm" },
      { kind: "wind", message: "Vent faible : vitesse mini 2.6 kn, passage très lent" },
    ]);
  });

  // Whole hours in the runner's own zone, like the clock the app writes.
  const night = (departure: string, arrival: string): PassageReport => ({
    ...passage({ departure_time: departure, arrival_time: arrival }),
    ends: {
      departure: { tide: null, night: true, sun: { sunrise: "2026-12-23T07:52:00Z", sunset: "2026-12-23T16:01:00Z" } },
      arrival: { tide: null, night: true, sun: { sunrise: "2026-12-23T07:50:00Z", sunset: "2026-12-23T15:59:00Z" } },
    },
  });

  it("tells the ends at night with the hour that says so, after the current and before the rest", () => {
    const report = night("2026-12-23T05:00:00Z", "2026-12-23T18:00:00Z");
    const alerts = alertsOf(
      { ...report, warnings: ["trajet long"], notices: undefined },
      complexity({
        warnings: [
          { kind: "current", level: 3, message: "Vent contre courant", affected_segments: [0] },
          { kind: "wind", level: 4, message: "Vent fort", affected_segments: [0] },
        ],
      }),
      true,
    );
    expect(alerts).toEqual([
      { kind: "wind", message: "Vent fort" },
      { kind: "current", message: "Vent contre courant" },
      { kind: "night", message: `Départ de nuit : lever du soleil à ${fmtClock("2026-12-23T07:52:00Z")}` },
      { kind: "night", message: `Arrivée de nuit : coucher du soleil à ${fmtClock("2026-12-23T15:59:00Z")}` },
      { kind: "other", message: "Trajet long" },
    ]);
  });

  it("says nothing of the night to a reader who does not avoid it, nor without the server's word", () => {
    const kinds = (p: PassageReport, avoid: boolean) => alertsOf(p, complexity({ warnings: [] }), avoid).map((a) => a.kind);
    expect(kinds(night("2026-12-23T05:00:00Z", "2026-12-23T18:00:00Z"), false)).not.toContain("night");
    expect(kinds(passage(), true)).not.toContain("night");
  });

  it("says that the sun does not rise, in the polar night", () => {
    const report = night("2026-12-23T11:00:00Z", "2026-12-23T18:00:00Z");
    report.ends!.departure.sun = null;
    report.ends!.arrival.night = false;
    expect(alertsOf(report, complexity({ warnings: [] }), true).filter((a) => a.kind === "night")).toEqual([
      { kind: "night", message: "Départ de nuit : le soleil ne se lève pas ce jour-là" },
    ]);
  });
});
