// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { afterEach, describe, it, expect, vi } from "vitest";
import {
  resolveInitialSession,
  tomorrowRoundedLocal,
  defaultSweepLatest,
  type InitialSessionInput,
} from "./initial";
import { parsePlanUrl } from "../parseUrl";
import type { PlanDraft } from "../draft";
import type { LastSimulation } from "../lastSimulation";
import type { PassageReport, ComplexityScore, PassageWindow } from "../types";
import { toTzAware } from "../../domain/datetime";
import { defaultPolarConfig, type PolarConfig } from "../../config/polarConfig";

// Fixed clock, well before every timestamp below unless stated otherwise.
const NOW = new Date("2026-09-02T10:00:00").getTime();
const FUTURE = "2026-09-10T08:00";
const PAST = "2026-01-01T08:00";
const FINGERPRINT = "arome|cruiser_30ft||c0.75";

const MARSEILLE: [number, number] = [43.29, 5.37];
const PORQUEROLLES: [number, number] = [43.0, 6.2];
const TOULON: [number, number] = [43.1, 5.93];

const passage = (): PassageReport => ({
  archetype: "cruiser_30ft",
  departure_time: toTzAware(FUTURE),
  arrival_time: toTzAware("2026-09-10T18:00"),
  duration_h: 10,
  distance_nm: 55,
  efficiency: 0.75,
  model: "meteofrance_arome_france_hd",
  segments: [],
  warnings: [],
});

const complexity = (): ComplexityScore => ({
  level: 2,
  label: "Modéré",
  wind_level: 2,
  wind_label: "Modéré",
  sea_level: 1,
  sea_label: "Calme",
  tws_max_kn: 14,
  hs_max_m: 0.8,
  rationale: "",
});

const aWindow = (): PassageWindow => ({
  departure: "2026-09-10T08:00:00+02:00",
  arrival: "2026-09-10T18:00:00+02:00",
  duration_h: 10,
  distance_nm: 55,
  complexity: { level: 2, label: "Modéré", tws_max_kn: 14, rationale: "" },
  conditions_summary: {
    tws_min_kn: 8,
    tws_max_kn: 14,
    predominant_sail_angle: "largue",
    hs_min_m: 0.3,
    hs_max_m: 0.8,
  },
  warnings: [],
});

/** A kept plan leaving at `departure`, `hours` long. */
const single = (departure: string, hours: number): NonNullable<LastSimulation["single"]> => ({
  departure,
  passage: {
    ...passage(),
    departure_time: toTzAware(departure),
    arrival_time: new Date(new Date(departure).getTime() + hours * 3_600_000).toISOString(),
    duration_h: hours,
  },
  complexity: complexity(),
  forecastUpdatedAt: "2026-09-02T06:00:00Z",
});

const cache = (over: Partial<LastSimulation> = {}): LastSimulation => ({
  v: 1,
  waypoints: [MARSEILLE, PORQUEROLLES],
  archetype: "cruiser_30ft",
  configFingerprint: FINGERPRINT,
  mode: "single",
  single: {
    departure: FUTURE,
    passage: passage(),
    complexity: complexity(),
    forecastUpdatedAt: "2026-09-02T06:00:00Z",
  },
  cachedAt: NOW - 3600_000,
  ...over,
});

const compareBlock = (over: Partial<NonNullable<LastSimulation["compare"]>> = {}) => ({
  sweepEarliest: "2026-09-11T06:00",
  sweepLatest: "2026-09-13T06:00",
  sweepIntervalHours: 6,
  windows: [aWindow()],
  metaWarnings: [{ code: "", params: {}, message: "modèle dégradé" }],
  forecastUpdatedAt: "2026-09-02T05:00:00Z",
  ...over,
});

const draft = (over: Partial<PlanDraft> = {}): PlanDraft => ({
  waypoints: [TOULON, PORQUEROLLES],
  // Par defaut le brouillon est parti de la meme route que celle qu'il porte :
  // les tests d'avant la precedence n'avaient pas d'URL concurrente.
  originWaypoints: over.waypoints ?? [TOULON, PORQUEROLLES],
  departure: FUTURE,
  timeAnchor: "departure",
  archetype: "racer_35ft",
  mode: "compare",
  sweepEarliest: "2026-09-12T06:00",
  sweepLatest: "2026-09-14T06:00",
  sweepIntervalHours: 2,
  savedAt: NOW - 60_000,
  ...over,
});

const wptsParam = (wpts: [number, number][]) =>
  wpts.map(([lat, lon]) => `${lat.toFixed(5)},${lon.toFixed(5)}`).join(";");

function resolve(over: Partial<InitialSessionInput> = {}, polar?: PolarConfig) {
  return resolveInitialSession({
    url: parsePlanUrl(""),
    draft: null,
    cache: null,
    polarConfig: polar ?? defaultPolarConfig(),
    configFingerprint: FINGERPRINT,
    now: NOW,
    ...over,
  });
}

describe("resolveInitialSession: route precedence", () => {
  it.each([
    [
      "draft over URL and cache, quand l'URL porte la route d'origine du brouillon",
      {
        draft: draft({ originWaypoints: [MARSEILLE, PORQUEROLLES] }),
        url: parsePlanUrl(`?wpts=${wptsParam([MARSEILLE, PORQUEROLLES])}`),
        cache: cache(),
      },
      "draft",
      [TOULON, PORQUEROLLES],
    ],
    [
      "URL over cache",
      { url: parsePlanUrl(`?wpts=${wptsParam([TOULON, PORQUEROLLES])}`), cache: cache() },
      "url",
      [TOULON, PORQUEROLLES],
    ],
    ["cache when the URL is silent", { cache: cache() }, "cache", [MARSEILLE, PORQUEROLLES]],
    ["nothing at all", {}, "none", []],
  ])("takes %s", (_label, input, source, waypoints) => {
    const s = resolve(input);
    expect(s.sources.route).toBe(source);
    // The URL rounds to 5 decimals, so compare on that precision.
    expect(s.waypoints.map(([a, b]) => [+a.toFixed(5), +b.toFixed(5)])).toEqual(waypoints);
  });

  it("ignores a URL carrying a single waypoint, and falls back to the cache", () => {
    const s = resolve({
      url: parsePlanUrl(`?wpts=${wptsParam([MARSEILLE])}`),
      cache: cache(),
    });
    // One waypoint is a parse error, so nothing usable comes out of the URL.
    expect(s.urlError).not.toBeNull();
    expect(s.sources.route).toBe("cache");
  });

  it("ignores a cache holding fewer than two waypoints", () => {
    const s = resolve({ cache: cache({ waypoints: [MARSEILLE] }) });
    expect(s.sources.route).toBe("none");
    expect(s.waypoints).toEqual([]);
  });
});

describe("resolveInitialSession: brouillon contre URL", () => {
  const urlRoute = parsePlanUrl(
    `?wpts=${wptsParam([MARSEILLE, PORQUEROLLES])}&archetype=cata_38ft&departure=${FUTURE}`,
  );

  // Le brouillon parle pour la route dont il est parti et pour aucune autre.
  // Chaque ligne : origine du brouillon, URL, qui seme la session.
  it.each([
    ["URL muette, origine quelconque", [TOULON, MARSEILLE] as [number, number][], parsePlanUrl(""), "draft"],
    ["URL muette, origine inconnue", null, parsePlanUrl(""), "draft"],
    ["URL egale a l'origine", [MARSEILLE, PORQUEROLLES] as [number, number][], urlRoute, "draft"],
    ["URL differente de l'origine", [TOULON, MARSEILLE] as [number, number][], urlRoute, "url"],
    ["origine vide, dessin parti de zero", [] as [number, number][], urlRoute, "url"],
    ["origine inconnue, brouillon d'avant le champ", null, urlRoute, "url"],
  ])("%s => %s", (_label, origin, url, expected) => {
    const s = resolve({ draft: draft({ originWaypoints: origin }), url });
    expect(s.sources.route).toBe(expected);
  });

  it("laisse tomber le brouillon en entier, pas seulement sa route", () => {
    const s = resolve({
      draft: draft({ originWaypoints: [TOULON, MARSEILLE] }),
      url: urlRoute,
    });
    expect(s.sources.route).toBe("url");
    // Bateau, depart, mode, plage de balayage : rien du brouillon ne subsiste.
    expect(s.archetype).toBe("cata_38ft");
    expect(s.sources.boat).toBe("url");
    expect(s.departure).toBe(FUTURE);
    expect(s.sources.departure).toBe("url");
    expect(s.mode).toBe("single");
    expect(s.sweepIntervalHours).toBe(3);
    // Et la page n'ouvre pas en etat perime : elle calcule ce que le lien demande.
    expect(s.isStale).toBe(false);
    expect(s.mount.fetch).toBe("single");
  });

  it("restaure le resultat en cache quand l'URL gagne contre le brouillon", () => {
    const s = resolve({
      draft: draft({ originWaypoints: [TOULON, MARSEILLE] }),
      url: parsePlanUrl(
        `?wpts=${wptsParam([MARSEILLE, PORQUEROLLES])}&departure=${FUTURE}`,
      ),
      cache: cache(),
    });
    expect(s.sources.route).toBe("url");
    expect(s.passage).not.toBeNull();
    expect(s.mount.fetch).toBeNull();
  });

  it("garde l'origine du brouillon restaure, et non sa route courante", () => {
    const origin: [number, number][] = [MARSEILLE, PORQUEROLLES];
    const s = resolve({ draft: draft({ originWaypoints: origin }), url: urlRoute });
    expect(s.waypoints).toEqual([TOULON, PORQUEROLLES]);
    expect(s.originWaypoints).toEqual(origin);
  });

  it("fait de la route semee l'origine quand il n'y a pas de brouillon", () => {
    const fromUrl = resolve({ url: urlRoute });
    expect(fromUrl.originWaypoints).toEqual(fromUrl.waypoints);
    const fromCache = resolve({ cache: cache() });
    expect(fromCache.originWaypoints).toEqual(fromCache.waypoints);
    expect(resolve().originWaypoints).toEqual([]);
  });
});

describe("resolveInitialSession: boat precedence", () => {
  const customized: PolarConfig = { ...defaultPolarConfig(), base: "racer_40ft", spi: "asymmetric" };

  it.each([
    [
      "a customized polar over everything",
      customized,
      { url: parsePlanUrl(`?wpts=${wptsParam([MARSEILLE, PORQUEROLLES])}&archetype=cata_38ft`), cache: cache() },
      "racer_40ft",
      "polar",
    ],
    [
      "the draft over the URL, sur la route dont il est parti",
      undefined,
      {
        draft: draft({ originWaypoints: [MARSEILLE, PORQUEROLLES] }),
        url: parsePlanUrl(`?wpts=${wptsParam([MARSEILLE, PORQUEROLLES])}&archetype=cata_38ft`),
      },
      "racer_35ft",
      "draft",
    ],
    [
      "the URL over a draft parti d'une autre route",
      undefined,
      {
        draft: draft({ originWaypoints: [TOULON, MARSEILLE] }),
        url: parsePlanUrl(`?wpts=${wptsParam([MARSEILLE, PORQUEROLLES])}&archetype=cata_38ft`),
      },
      "cata_38ft",
      "url",
    ],
    [
      "the URL over the cache",
      undefined,
      { url: parsePlanUrl(`?wpts=${wptsParam([MARSEILLE, PORQUEROLLES])}&archetype=cata_38ft`), cache: cache() },
      "cata_38ft",
      "url",
    ],
    ["the cache over the default", undefined, { cache: cache({ archetype: "cata_38ft" }) }, "cata_38ft", "cache"],
    ["the /config default", undefined, {}, "cruiser_30ft", "default"],
  ])("takes %s", (_label, polar, input, slug, source) => {
    const s = resolve(input, polar);
    expect(s.archetype).toBe(slug);
    expect(s.sources.boat).toBe(source);
  });
});

describe("resolveInitialSession: departure precedence and freshness", () => {
  it.each([
    ["the draft", { draft: draft({ departure: "2026-09-11T09:00" }) }, "2026-09-11T09:00", "draft"],
    [
      "the URL",
      { url: parsePlanUrl(`?wpts=${wptsParam([MARSEILLE, PORQUEROLLES])}&departure=2026-09-12T07:00`) },
      "2026-09-12T07:00",
      "url",
    ],
    ["the cached single-mode run", { cache: cache() }, FUTURE, "cache"],
    [
      "the cached sweep start when there is no single run",
      { cache: cache({ single: undefined, mode: "compare", compare: compareBlock() }) },
      "2026-09-11T06:00",
      "cache",
    ],
  ])("takes %s", (_label, input, departure, source) => {
    const s = resolve(input);
    expect(s.departure).toBe(departure);
    expect(s.sources.departure).toBe(source);
  });

  it.each([
    ["a draft left overnight", { draft: draft({ departure: PAST }) }],
    [
      "a bookmarked link from last winter",
      { url: parsePlanUrl(`?wpts=${wptsParam([MARSEILLE, PORQUEROLLES])}&departure=${PAST}`) },
    ],
    ["an expired cache", { cache: cache({ single: undefined, mode: "compare", compare: compareBlock({ sweepEarliest: PAST }) }) }],
  ])("falls back to tomorrow rather than seeding a past departure from %s", (_label, input) => {
    const s = resolve(input);
    expect(s.departure).toBe(tomorrowRoundedLocal(NOW));
    expect(s.sources.departure).toBe("default");
  });

  it("derives the sweep range from the resolved departure by default", () => {
    const s = resolve();
    expect(s.sweepEarliest).toBe(s.departure);
    expect(s.sweepLatest).toBe(defaultSweepLatest(s.departure));
    expect(s.sweepIntervalHours).toBe(3);
  });

  it("prefers the draft sweep, then the cached one", () => {
    expect(resolve({ draft: draft(), cache: cache({ compare: compareBlock() }) })).toMatchObject({
      sweepEarliest: "2026-09-12T06:00",
      sweepLatest: "2026-09-14T06:00",
      sweepIntervalHours: 2,
    });
    expect(resolve({ cache: cache({ compare: compareBlock() }) })).toMatchObject({
      sweepEarliest: "2026-09-11T06:00",
      sweepLatest: "2026-09-13T06:00",
      sweepIntervalHours: 6,
    });
  });
});

describe("resolveInitialSession: mode and staleness", () => {
  it("opens on the drafted mode, then the cached one, then single", () => {
    expect(resolve({ draft: draft({ mode: "compare" }) }).mode).toBe("compare");
    expect(resolve({ cache: cache({ mode: "compare" }) }).mode).toBe("compare");
    expect(resolve().mode).toBe("single");
  });

  it("opens stale on a restored draft, and computes nothing", () => {
    const s = resolve({ draft: draft(), cache: cache() });
    expect(s.isStale).toBe(true);
    expect(s.passage).toBeNull();
    expect(s.windows).toBeNull();
    expect(s.mount).toEqual({ rewriteUrl: false, fetch: null });
  });

  it("is not stale when the route came from the URL or the cache", () => {
    expect(resolve({ cache: cache() }).isStale).toBe(false);
  });

  it("skips the pick-a-mode step as soon as a route exists", () => {
    expect(resolve({ cache: cache() }).actionTaken).toBe(true);
    expect(resolve({ draft: draft() }).actionTaken).toBe(true);
    expect(resolve({ draft: draft({ waypoints: [TOULON] }) }).actionTaken).toBe(false);
    expect(resolve().actionTaken).toBe(false);
  });
});

describe("resolveInitialSession: restoring results from the URL (path A)", () => {
  const url = parsePlanUrl(
    `?wpts=${wptsParam([MARSEILLE, PORQUEROLLES])}&departure=${FUTURE}&archetype=cruiser_30ft`,
  );

  it("restores the passage when route, boat, fingerprint and departure all match", () => {
    const s = resolve({ url, cache: cache() });
    expect(s.passage?.distance_nm).toBe(55);
    expect(s.complexity?.level).toBe(2);
    expect(s.forecastUpdatedAt).toBe("2026-09-02T06:00:00Z");
    expect(s.mount).toEqual({ rewriteUrl: false, fetch: null });
  });

  it.each([
    ["another route", cache({ waypoints: [TOULON, PORQUEROLLES] })],
    ["another boat", cache({ archetype: "cata_38ft" })],
    ["another /config fingerprint", cache({ configFingerprint: "gfs|cruiser_30ft||c1" })],
    ["no fingerprint at all (pre-config era)", cache({ configFingerprint: undefined })],
  ])("computes instead of restoring a cache about %s", (_label, stale) => {
    const s = resolve({ url, cache: stale });
    expect(s.passage).toBeNull();
    expect(s.mount).toEqual({ rewriteUrl: false, fetch: "single" });
  });

  it("restores the sweep table even when the departure does not match", () => {
    const s = resolve({
      url,
      cache: cache({ mode: "compare", single: undefined, compare: compareBlock() }),
    });
    expect(s.windows).toHaveLength(1);
    expect(s.metaWarnings).toEqual([{ code: "", params: {}, message: "modèle dégradé" }]);
    // Each result comes back with its own date, and no plan has none.
    expect(s.windowsUpdatedAt).toBe("2026-09-02T05:00:00Z");
    expect(s.forecastUpdatedAt).toBeNull();
    expect(s.mount.fetch).toBeNull();
  });

  it("computes when there is no cache at all", () => {
    expect(resolve({ url }).mount).toEqual({ rewriteUrl: false, fetch: "single" });
  });

  it.each([
    ["with no kept plan", null],
    ["with the plan of a past winter still on the device", cache({ single: single(PAST, 10) })],
    ["with a kept plan of another route", cache({ waypoints: [TOULON, PORQUEROLLES] })],
  ])("computes nothing by itself for an old link, %s", (_label, kept) => {
    const s = resolve({
      url: parsePlanUrl(
        `?wpts=${wptsParam([MARSEILLE, PORQUEROLLES])}&departure=${PAST}&archetype=cruiser_30ft`,
      ),
      cache: kept,
    });
    // The URL departure has passed, so the slider falls back to tomorrow: a
    // date the reader did not ask for.
    expect(s.waypoints).toHaveLength(2);
    expect(s.departure).toBe(tomorrowRoundedLocal(NOW));
    expect(s.passage).toBeNull();
    expect(s.mount).toEqual({ rewriteUrl: false, fetch: null });
  });

  it("computes a link that names no departure", () => {
    const s = resolve({ url: parsePlanUrl(`?wpts=${wptsParam([MARSEILLE, PORQUEROLLES])}`) });
    expect(s.mount.fetch).toBe("single");
  });
});

describe("resolveInitialSession: restoring results from the cache (path B)", () => {
  it("restores and rewrites the address bar without touching the network", () => {
    const s = resolve({ cache: cache({ compare: compareBlock() }) });
    expect(s.passage?.distance_nm).toBe(55);
    expect(s.windows).toHaveLength(1);
    expect(s.forecastUpdatedAt).toBe("2026-09-02T06:00:00Z");
    expect(s.windowsUpdatedAt).toBe("2026-09-02T05:00:00Z");
    expect(s.mount).toEqual({ rewriteUrl: true, fetch: null });
  });

  it.each([
    ["the /config fingerprint moved", cache({ configFingerprint: "gfs|cruiser_30ft||c1" })],
    ["the customized polar re-pinned the boat", cache({ archetype: "cata_38ft" })],
  ])("recomputes when %s, keeping the route seeded", (_label, stale) => {
    const polar: PolarConfig = { ...defaultPolarConfig(), base: "cruiser_30ft", spi: "asymmetric" };
    const s = resolveInitialSession({
      url: parsePlanUrl(""),
      draft: null,
      cache: stale,
      polarConfig: polar,
      configFingerprint: FINGERPRINT,
      now: NOW,
    });
    expect(s.waypoints).toHaveLength(2);
    expect(s.passage).toBeNull();
    expect(s.mount).toEqual({ rewriteUrl: true, fetch: "single" });
  });

  it("computes a cached route whose results could not be restored", () => {
    // What a cache from before the server decided the sea state reads as:
    // the route and the boat, no result (see `parseLastSimulation`).
    const s = resolve({ cache: cache({ single: undefined }) });
    expect(s.waypoints).toHaveLength(2);
    expect(s.passage).toBeNull();
    expect(s.mount).toEqual({ rewriteUrl: true, fetch: "single" });
  });

  it("gives back the route of a plan arrived long ago, not its figures under tomorrow's date", () => {
    const s = resolve({ cache: cache({ single: single(PAST, 10) }) });
    expect(s.waypoints).toHaveLength(2);
    expect(s.departure).toBe(tomorrowRoundedLocal(NOW));
    expect(s.passage).toBeNull();
    expect(s.mount).toEqual({ rewriteUrl: false, fetch: null });
  });
});

describe("resolveInitialSession: the plan under way", () => {
  // Left two hours ago, seven hours to go.
  const LEFT = "2026-09-02T08:00";
  const left = (over: Partial<LastSimulation> = {}) =>
    cache({ single: single(LEFT, 9), ...over });
  const link = (extra = "") =>
    parsePlanUrl(
      `?wpts=${wptsParam([MARSEILLE, PORQUEROLLES])}&departure=${LEFT}&archetype=cruiser_30ft${extra}`,
    );

  it.each([
    ["the address of the plan", { url: link(), cache: left() }],
    ["a silent address", { cache: left() }],
    ["the address of a comparison it was in", { url: link("&compare=slots&from=2026-09-02T08:00&to=2026-09-04T08:00&step=3"), cache: left({ mode: "compare", compare: compareBlock() }) }],
    ["settings moved since", { url: link(), cache: left({ configFingerprint: "gfs|cruiser_30ft||c1" }) }],
  ])("comes back whole, on its own departure, from %s", (_label, input) => {
    const s = resolve(input);
    expect(s.departure).toBe(LEFT);
    expect(s.passage?.distance_nm).toBe(55);
    expect(s.mode).toBe("single");
    expect(s.forecastUpdatedAt).toBe("2026-09-02T06:00:00Z");
    expect(s.isStale).toBe(false);
    expect(s.mount.fetch).toBeNull();
  });

  it.each([
    ["an hour before its arrival", "2026-09-02T16:00", true],
    ["late, the evening after", "2026-09-02T23:00", true],
    ["two days later", "2026-09-04T17:00", false],
  ])("%s", (_label, now, there) => {
    const s = resolve({ url: link(), cache: left(), now: new Date(now).getTime() });
    expect(s.passage !== null).toBe(there);
    expect(s.mount.fetch).toBeNull();
  });

  it("does not stand in for another link", () => {
    const other = parsePlanUrl(
      `?wpts=${wptsParam([MARSEILLE, PORQUEROLLES])}&departure=${FUTURE}&archetype=cruiser_30ft`,
    );
    const s = resolve({ url: other, cache: left() });
    expect(s.departure).toBe(FUTURE);
    expect(s.passage).toBeNull();
    const boat = parsePlanUrl(
      `?wpts=${wptsParam([MARSEILLE, PORQUEROLLES])}&departure=${LEFT}&archetype=cata_38ft`,
    );
    expect(resolve({ url: boat, cache: left() }).passage).toBeNull();
    expect(resolve({ url: link("&eff=0.9"), cache: left(), configFingerprint: `${FINGERPRINT}|link:m|e0.9` }).passage).toBeNull();
  });

  it("keeps its departure under the edits of this tab", () => {
    const s = resolve({
      url: link(),
      cache: left(),
      draft: draft({ originWaypoints: [MARSEILLE, PORQUEROLLES], departure: LEFT }),
    });
    expect(s.departure).toBe(LEFT);
    expect(s.isStale).toBe(true);
    expect(s.mount.fetch).toBeNull();
  });
});

describe("resolveInitialSession: malformed URL", () => {
  it("reports the parse error and still seeds from the cache", () => {
    const s = resolve({ url: parsePlanUrl("?wpts=nope;nope"), cache: cache() });
    expect(s.urlError).toMatch(/Waypoints invalides/);
    expect(s.sources.route).toBe("cache");
  });

  it("carries the map centre hint through", () => {
    expect(resolve({ url: parsePlanUrl("?center=43.29,5.37") }).center).toEqual([43.29, 5.37]);
  });
});

describe("date helpers", () => {
  it("puts tomorrow's default on the hour, same hour as now", () => {
    const d = new Date("2026-09-02T10:37:42");
    expect(tomorrowRoundedLocal(d.getTime())).toBe("2026-09-03T10:00");
  });

  it("ends a default sweep two days after its start", () => {
    expect(defaultSweepLatest("2026-09-03T10:00")).toBe("2026-09-05T10:00");
  });
});

describe("resolveInitialSession: the settings a link carries (#534)", () => {
  const route = `?wpts=${wptsParam([MARSEILLE, PORQUEROLLES])}&departure=${FUTURE}&archetype=cruiser_30ft`;

  it("hands them to the session, and nothing when the link has none", () => {
    expect(resolve({ url: parsePlanUrl(route) }).link).toBeNull();
    expect(resolve({ url: parsePlanUrl(`${route}&motor=4,5.5&eff=0.85`) }).link).toEqual({
      motor: { thresholdKn: 4, speedKn: 5.5 },
      efficiency: 0.85,
    });
  });

  it("does not restore a plan computed on the reader's own settings for a link that carries others", () => {
    // PlanPage folds the link into the fingerprint it hands over; the cache
    // was written under the plain one.
    const s = resolve({
      url: parsePlanUrl(`${route}&motor=4,5.5`),
      cache: cache(),
      configFingerprint: `${FINGERPRINT}|link:m4/5.5|e`,
    });
    expect(s.passage).toBeNull();
    expect(s.mount.fetch).toBe("single");
  });

  it("keeps them in the address bar it rewrites from the cache", () => {
    const s = resolve({
      url: parsePlanUrl("?eff=0.9"),
      cache: cache(),
      configFingerprint: `${FINGERPRINT}|link:m|e0.9`,
    });
    expect(s.link).toEqual({ motor: null, efficiency: 0.9 });
    expect(s.mount.rewriteUrl).toBe(true);
  });
});

describe("resolveInitialSession: the phone changed time zone since the plan", () => {
  afterEach(() => {
    vi.unstubAllEnvs();
  });

  it.each([
    ["the plan last computed", ""],
    ["the address of that plan", `?wpts=${wptsParam([MARSEILLE, PORQUEROLLES])}&archetype=cruiser_30ft&departure=${encodeURIComponent("2026-09-10T08:00:00+02:00")}`],
  ])("keeps the instant and the figures of %s", (_label, search) => {
    vi.stubEnv("TZ", "Europe/Paris");
    const kept = cache({ single: single(FUTURE, 10) });
    vi.stubEnv("TZ", "Europe/London");
    const s = resolve({ url: parsePlanUrl(search), cache: kept });
    expect(s.departure).toBe("2026-09-10T07:00");
    expect(s.passage).not.toBeNull();
    expect(s.mount.fetch).toBeNull();
  });
});
