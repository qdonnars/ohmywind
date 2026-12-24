// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

/**
 * The links of the connector to a comparison (docs/design/CONTRAT-moteur-mcp.md).
 *
 * The connector writes them, this page reads them, and the two are released
 * apart: the addresses of `CONTRACT` are the contract itself, copied to a test
 * on each side. Changing one here without the other breaks links already sent.
 *
 * From the address to the screen: the parsing, the session it seeds, what is
 * asked of the server, and what the address bar says next. The backend is
 * faked; the link is real.
 */

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, renderHook, waitFor } from "@testing-library/react";
import { buildPlanUrl, isParsedOk, parsePlanUrl, withCompare, type ParsedPlanParams } from "../parseUrl";
import { resolveInitialSession, type InitialSession } from "./initial";
import { currentConfigFingerprint, usePlanSession } from "./usePlanSession";
import { loadPlanDraft, savePlanDraft } from "../draft";
import { loadLastSimulation } from "../lastSimulation";
import { loadPolarConfig } from "../../config/polarConfig";
import { isPlanDeparture } from "../compare/slots";
import { toNaiveLocal, toTzAware } from "../../domain/datetime";
import type { ComplexityScore, PassageReport, PassageWindow } from "../types";

const CONTRACT = {
  slots:
    "/plan?wpts=48.641,-2.028;48.838,-1.603&departure=2026-12-23T10%3A00%3A00%2B01%3A00&archetype=cruiser_30ft" +
    "&compare=slots&from=2026-12-23T07%3A00%3A00%2B01%3A00&to=2026-12-23T18%3A00%3A00%2B01%3A00&step=1",
  tracks:
    "/plan?wpts=47.630,-3.260;47.680,-3.460;47.850,-3.940&departure=2026-12-23T06%3A00%3A00%2B01%3A00&archetype=cruiser_30ft" +
    "&compare=tracks&alt=47.630,-3.260;47.600,-3.480;47.850,-3.940&names=Par%20le%20nord%7CPar%20le%20sud",
  plan: "/plan?wpts=48.641,-2.028;48.838,-1.603&departure=2026-12-23T10%3A00%3A00%2B01%3A00&archetype=cruiser_30ft",
};

const NOW = Date.parse("2026-12-22T16:00:00+01:00");
/** The reader's clock, whatever timezone the runner uses. */
const local = (iso: string) => toNaiveLocal(new Date(iso));
const day23 = (hour: string) => local(`2026-12-23T${hour}:00+01:00`);

const SAINT_MALO: [number, number] = [48.641, -2.028];
const GRANVILLE: [number, number] = [48.838, -1.603];
const NORTH: [number, number][] = [[47.63, -3.26], [47.68, -3.46], [47.85, -3.94]];
const SOUTH: [number, number][] = [[47.63, -3.26], [47.6, -3.48], [47.85, -3.94]];

const fetchPassage = vi.fn();
const fetchPassageWindows = vi.fn();
vi.mock("../../api/passage", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../../api/passage")>()),
  fetchPassage: (...args: unknown[]) => fetchPassage(...args),
  fetchPassageWindows: (...args: unknown[]) => fetchPassageWindows(...args),
}));
const prepareRoute = vi.fn();
vi.mock("../repair/client", () => ({ prepareRoute: (...args: unknown[]) => prepareRoute(...args) }));
vi.mock("../../api/forecastCache", () => ({
  buildForecastCacheSafe: () => Promise.resolve(undefined),
  singleWindowMs: () => ({ start: 0, end: 0 }),
  sweepWindowMs: () => ({ start: 0, end: 0 }),
  etaWindowMs: () => ({ start: 0, end: 0 }),
}));

const passageFrom = (departure: string, distance_nm = 22): PassageReport => ({
  archetype: "cruiser_30ft",
  departure_time: departure,
  arrival_time: new Date(Date.parse(departure) + 5 * 3_600_000).toISOString(),
  duration_h: 5,
  distance_nm,
  efficiency: 0.75,
  model: "meteofrance_arome_france_hd",
  segments: [],
  warnings: [],
});
const complexity: ComplexityScore = {
  level: 2,
  label: "Modéré",
  wind_level: 2,
  wind_label: "Modéré",
  sea_level: 1,
  sea_label: "Calme",
  tws_max_kn: 14,
  hs_max_m: 0.8,
  rationale: "",
};

interface SweepRequest {
  earliest: string;
  latest: string;
  intervalHours: number;
}

/** What the server answers to a sweep: every departure it was asked for. */
function windowsFor({ earliest, latest, intervalHours }: SweepRequest): PassageWindow[] {
  const list: PassageWindow[] = [];
  for (let at = Date.parse(earliest); at <= Date.parse(latest); at += intervalHours * 3_600_000) {
    const departure = new Date(at).toISOString();
    const passage = passageFrom(departure);
    list.push({
      departure,
      arrival: passage.arrival_time,
      duration_h: 5,
      distance_nm: 22,
      complexity: { level: 2, label: "Modéré", tws_max_kn: 14, rationale: "" },
      conditions_summary: {
        tws_min_kn: 8,
        tws_max_kn: 14,
        predominant_sail_angle: "largue",
        hs_min_m: 0.3,
        hs_max_m: 0.8,
      },
      warnings: [],
      passage,
      complexity_full: complexity,
    });
  }
  return list;
}

const here = () => window.location.pathname + window.location.search;
const decoded = () => decodeURIComponent(here());

function parsed(url: string): ParsedPlanParams {
  const result = parsePlanUrl(url.slice(url.indexOf("?")));
  if (!isParsedOk(result)) throw new Error(result.error);
  return result;
}

/** The session the page would mount on at this address, storage included. */
function landOn(url: string, now = NOW): InitialSession {
  window.history.replaceState(null, "", url);
  const search = parsePlanUrl(window.location.search);
  return resolveInitialSession({
    url: search,
    draft: loadPlanDraft(),
    cache: loadLastSimulation(),
    polarConfig: loadPolarConfig(),
    configFingerprint: currentConfigFingerprint(isParsedOk(search) ? search.link : null),
    now,
  });
}

/** The page's own mount: the session, then what it says is owed. */
function open(url: string, now = NOW) {
  const initial = landOn(url, now);
  const view = renderHook(() => usePlanSession(initial));
  act(() => {
    const { actions } = view.result.current;
    if (initial.mount.fetch === "single") actions.compute();
    if (initial.mount.fetch === "sweep") actions.computeWindows();
    if (initial.mount.fetch === "tracks") {
      for (const track of initial.tracks) if (!track.passage) actions.computeTrack(track.id);
    }
  });
  return { initial, ...view };
}

beforeEach(() => {
  vi.useFakeTimers({ toFake: ["Date"], now: NOW });
  localStorage.clear();
  sessionStorage.clear();
  fetchPassage.mockReset();
  fetchPassage.mockImplementation(({ departure, waypoints }: { departure: string; waypoints: [number, number][] }) =>
    Promise.resolve({
      passage: passageFrom(departure, waypoints[1][0] === 47.6 ? 37 : 32),
      complexity,
      forecast_updated_at: "2026-12-22T12:00:00Z",
    }),
  );
  fetchPassageWindows.mockReset();
  fetchPassageWindows.mockImplementation((request: SweepRequest) =>
    Promise.resolve({ windows: windowsFor(request), meta_notices: [], forecast_updated_at: "2026-12-22T12:00:00Z" }),
  );
  prepareRoute.mockReset();
  prepareRoute.mockImplementation((waypoints: [number, number][]) => Promise.resolve({ waypoints }));
});
afterEach(() => {
  vi.useRealTimers();
});

describe("the three addresses of the contract", () => {
  it("several departures: opens on them, all computed, the chosen one marked", async () => {
    const { result } = open(CONTRACT.slots);
    expect(result.current.state).toMatchObject({ mode: "compare", compareAxis: "slots", departure: day23("10:00") });
    await waitFor(() => expect(result.current.state.windows).toHaveLength(12));

    const { windows, departure } = result.current.state;
    expect(windows!.map((w) => local(w.departure))).toEqual(
      ["07", "08", "09", "10", "11", "12", "13", "14", "15", "16", "17", "18"].map((h) => day23(`${h}:00`)),
    );
    expect(windows!.filter((w) => isPlanDeparture(w, departure)).map((w) => local(w.departure))).toEqual([day23("10:00")]);
    // One request: the plan's own passage comes out of the sweep.
    expect(fetchPassage).not.toHaveBeenCalled();
    act(() => result.current.actions.closeCompare());
    expect(local(result.current.state.passage!.departure_time)).toBe(day23("10:00"));
    expect(fetchPassage).not.toHaveBeenCalled();
  });

  it("two routes: opens on them at the chosen hour, named, the chosen one in the plan", async () => {
    const { result } = open(CONTRACT.tracks);
    expect(result.current.state).toMatchObject({ mode: "compare", compareAxis: "tracks", departure: day23("06:00") });
    expect(result.current.state.waypoints).toEqual(NORTH);
    expect(result.current.state.tracks.map((o) => [o.name, o.waypoints])).toEqual([
      ["Par le nord", NORTH],
      ["Par le sud", SOUTH],
    ]);
    await waitFor(() => expect(result.current.state.tracks.every((o) => o.passage)).toBe(true));
    expect(fetchPassage).toHaveBeenCalledTimes(2);
    // The plan's own route is computed once, for the list and for the plan.
    act(() => result.current.actions.closeCompare());
    expect(result.current.state.passage?.distance_nm).toBe(32);
    expect(fetchPassage).toHaveBeenCalledTimes(2);
  });

  it("one route, one hour: opens the plan", async () => {
    const { result } = open(CONTRACT.plan);
    expect(result.current.state).toMatchObject({ mode: "single", departure: day23("10:00") });
    await waitFor(() => expect(result.current.state.passage).not.toBeNull());
    expect(fetchPassageWindows).not.toHaveBeenCalled();
    expect(here()).not.toContain("compare");
  });

  it("read the same written without encoding, as the contract prints them", () => {
    expect(parsed(decodeURIComponent(CONTRACT.slots))).toEqual(parsed(CONTRACT.slots));
    expect(parsed(decodeURIComponent(CONTRACT.tracks))).toEqual(parsed(CONTRACT.tracks));
  });
});

describe("a value that cannot be read", () => {
  const slots = (tail: string) => `${CONTRACT.plan}&compare=slots${tail}`;
  const FROM = "&from=2026-12-23T07:00:00%2B01:00";
  const TO = "&to=2026-12-23T18:00:00%2B01:00";

  it.each([
    ["an unknown comparison", `${CONTRACT.plan}&compare=boats`],
    ["no dates", slots("&step=1")],
    ["dates that are none", slots("&from=demain&to=2026-13-45T99:00&step=1")],
    ["from after to", slots("&from=2026-12-23T18:00:00%2B01:00&to=2026-12-23T07:00:00%2B01:00&step=1")],
    ["a sweep wholly past", slots("&from=2026-12-20T07:00:00%2B01:00&to=2026-12-20T18:00:00%2B01:00&step=1")],
    ["an end beyond the forecast", slots(`${FROM}&to=2027-01-20T07:00:00%2B01:00&step=6`)],
    ["no step", slots(`${FROM}${TO}`)],
    ["a null step", slots(`${FROM}${TO}&step=0`)],
    ["a negative step", slots(`${FROM}${TO}&step=-1`)],
    ["a broken step", slots(`${FROM}${TO}&step=1.5`)],
    ["no other route", `${CONTRACT.plan}&compare=tracks&names=A|B`],
    ["another route with an invalid point", `${CONTRACT.plan}&compare=tracks&alt=47.6,-3.2;abc,1`],
    ["another route off the globe", `${CONTRACT.plan}&compare=tracks&alt=47.6,-3.2;147.6,-3.2`],
    ["another route of one point", `${CONTRACT.plan}&compare=tracks&alt=47.6,-3.2`],
    ["the same route again", `${CONTRACT.plan}&compare=tracks&alt=48.641,-2.028;48.838,-1.603`],
  ])("%s: the plan opens at the chosen hour, and the address forgets it", async (_, url) => {
    const { initial, result } = open(url);
    expect(initial).toMatchObject({
      mode: "single",
      waypoints: [SAINT_MALO, GRANVILLE],
      departure: day23("10:00"),
      mount: { rewriteUrl: false, fetch: "single" },
    });
    expect(initial.urlError).toBeNull();
    expect(here()).not.toMatch(/compare|from=|to=|step=|alt=|names=/);
    await waitFor(() => expect(result.current.state.passage).not.toBeNull());
  });

  it("the night is this plan's, the draught travels without being read yet", () => {
    expect(landOn(`${CONTRACT.slots}&draught=1.4&night=0`)).toEqual({
      ...landOn(CONTRACT.slots),
      link: { motor: null, efficiency: null, avoidNight: true },
    });
    expect(landOn(`${CONTRACT.plan}&draught=abc&night=`)).toEqual(landOn(CONTRACT.plan));
  });
});

describe("the options of a link", () => {
  const ALT_1 = "&alt=47.63,-3.26;47.6,-3.48;47.85,-3.94";
  const ALT_2 = "&alt=47.63,-3.26;47.5,-3.5;47.85,-3.94";
  const ALT_3 = "&alt=47.63,-3.26;47.4,-3.5;47.85,-3.94";
  const base = "/plan?wpts=47.63,-3.26;47.68,-3.46;47.85,-3.94&departure=2026-12-23T06:00&compare=tracks";
  const names = (url: string) => landOn(url).tracks.map((o) => o.name);

  it("are three at most", () => {
    expect(landOn(base + ALT_1 + ALT_2 + ALT_3).tracks).toHaveLength(3);
  });

  it("have a name only when the link gives one", () => {
    expect(names(base + ALT_1)).toEqual([undefined, undefined]);
    expect(names(`${base}${ALT_1}${ALT_2}&names=Nord|Sud`)).toEqual(["Nord", "Sud", undefined]);
    expect(names(`${base}${ALT_1}&names=%7C%20%20Par%20le%20%20sud%7Cdu%20trop`)).toEqual([undefined, "Par le sud"]);
    expect(names(`${base}${ALT_1}&names=${"x".repeat(500)}|b`)![0]).toHaveLength(40);
  });

  it("keep the name of their place when the one before is dropped", () => {
    expect(names(`${base}&alt=abc${ALT_2}&names=A|B|C`)).toEqual(["A", "C"]);
  });
});

describe("dates that have passed, departures off the grid", () => {
  it("starts at the first departure still ahead, on the grid of the link", () => {
    const s = landOn(CONTRACT.slots, Date.parse("2026-12-23T09:20:00+01:00"));
    expect(s).toMatchObject({ mode: "compare", departure: day23("10:00"), sweepEarliest: day23("10:00"), sweepLatest: day23("18:00") });
  });

  it("puts the plan on the first departure left when the chosen one has passed", () => {
    const s = landOn(CONTRACT.slots, Date.parse("2026-12-23T12:20:00+01:00"));
    expect(s).toMatchObject({ mode: "compare", departure: day23("13:00"), sweepEarliest: day23("13:00") });
  });

  it("computes a chosen departure the sweep has not, on the way back to the plan", async () => {
    const { result } = open(CONTRACT.slots.replace("departure=2026-12-23T10%3A00", "departure=2026-12-23T10%3A30"));
    await waitFor(() => expect(result.current.state.windows).toHaveLength(12));
    expect(result.current.state.departure).toBe(day23("10:30"));
    expect(result.current.state.passage).toBeNull();
    act(() => result.current.actions.closeCompare());
    await waitFor(() => expect(result.current.state.passage).not.toBeNull());
    expect(fetchPassage).toHaveBeenCalledTimes(1);
    expect(fetchPassage.mock.calls[0][0].departure).toBe(toTzAware(day23("10:30")));
  });

  it("computes the plan when the reader goes back before the sweep answers", async () => {
    fetchPassageWindows.mockReturnValue(new Promise(() => {}));
    const { result } = open(CONTRACT.slots);
    act(() => result.current.actions.closeCompare());
    await waitFor(() => expect(result.current.state.passage).not.toBeNull());
    expect(here()).not.toContain("compare");
  });
});

describe("what this browser remembers", () => {
  const draftOn = (waypoints: [number, number][]) =>
    savePlanDraft({
      waypoints: [...waypoints, [49, -1]],
      originWaypoints: waypoints,
      departure: "2026-12-24T09:00",
      timeAnchor: "arrival",
      archetype: "racer_35ft",
      mode: "single",
      sweepEarliest: "2026-12-24T09:00",
      sweepLatest: "2026-12-26T09:00",
      sweepIntervalHours: 6,
    });

  it.each([
    ["on the same route", [SAINT_MALO, GRANVILLE] as [number, number][]],
    ["on another", NORTH],
  ])("a draft %s gives way to the comparison", (_, waypoints) => {
    draftOn(waypoints);
    expect(landOn(CONTRACT.slots)).toMatchObject({
      mode: "compare",
      waypoints: [SAINT_MALO, GRANVILLE],
      departure: day23("10:00"),
      timeAnchor: "departure",
      archetype: "cruiser_30ft",
      sweepEarliest: day23("07:00"),
      sweepIntervalHours: 1,
      isStale: false,
    });
  });

  it("the same draft still wins over the plan's own link", () => {
    draftOn([SAINT_MALO, GRANVILLE]);
    expect(landOn(CONTRACT.plan)).toMatchObject({ isStale: true, archetype: "racer_35ft" });
  });

  it("another sweep of the same route is not shown for this one", async () => {
    const first = open(CONTRACT.slots);
    await waitFor(() => expect(first.result.current.state.windows).toHaveLength(12));
    first.unmount();
    const s = landOn(CONTRACT.slots.replace("step=1", "step=3"));
    expect(s.windows).toBeNull();
    expect(s.mount.fetch).toBe("sweep");
    // Its plan is, computed on the same route, boat and departure.
    expect(s.passage).not.toBeNull();
  });
});

describe("the address while a comparison is on screen", () => {
  it("reloads to the same departures without asking for them again", async () => {
    const first = open(CONTRACT.slots);
    await waitFor(() => expect(first.result.current.state.windows).toHaveLength(12));
    expect(decoded()).toBe(
      `/plan?wpts=48.64100,-2.02800;48.83800,-1.60300&departure=${toTzAware(day23("10:00"))}&archetype=cruiser_30ft` +
        `&compare=slots&from=${toTzAware(day23("07:00"))}&to=${toTzAware(day23("18:00"))}&step=1`,
    );
    first.unmount();

    const { initial, result } = open(here());
    expect(initial.mount.fetch).toBeNull();
    expect(result.current.state.windows).toHaveLength(12);
    expect(result.current.state).toMatchObject({ mode: "compare", departure: day23("10:00") });
    expect(result.current.state.passage).not.toBeNull();
    expect(fetchPassageWindows).toHaveBeenCalledTimes(1);

    act(() => result.current.actions.closeCompare());
    expect(here()).toBe(buildPlanUrl([SAINT_MALO, GRANVILLE], day23("10:00"), "cruiser_30ft"));
  });

  it("follows the window the reader sets, and comes back with the comparison", async () => {
    const { result } = open(CONTRACT.slots);
    await waitFor(() => expect(result.current.state.windows).toHaveLength(12));
    act(() => result.current.actions.applySweep({ earliest: day23("07:00"), latest: day23("18:00"), intervalHours: 3 }));
    await waitFor(() => expect(result.current.state.windows).toHaveLength(4));
    expect(here()).toContain("&step=3");
    act(() => result.current.actions.closeCompare());
    expect(here()).not.toContain("compare");
    act(() => result.current.actions.openCompare("slots"));
    expect(here()).toContain("&compare=slots");
    expect(fetchPassageWindows).toHaveBeenCalledTimes(2);
  });

  it("names the route retained first, each option keeping its name", async () => {
    const { result } = open(CONTRACT.tracks);
    await waitFor(() => expect(result.current.state.tracks.every((o) => o.passage)).toBe(true));
    act(() => result.current.actions.selectTrack("link1"));
    const back = parsed(here());
    expect(back.waypoints).toEqual(SOUTH);
    expect(back.compare).toEqual({
      axis: "tracks",
      name: "Par le sud",
      alternatives: [{ name: "Par le nord", waypoints: NORTH }],
    });
    act(() => result.current.actions.closeCompare());
    expect(here()).toBe(buildPlanUrl(SOUTH, day23("06:00"), "cruiser_30ft"));
  });

  it("leaves an edited plan to the draft: a reload brings the edit back", async () => {
    const first = open(CONTRACT.slots);
    await waitFor(() => expect(first.result.current.state.windows).toHaveLength(12));
    act(() => first.result.current.actions.insertWaypoint(0, 48.75, -1.9));
    expect(here()).not.toContain("compare");
    first.unmount();
    const s = landOn(here());
    expect(s.waypoints).toHaveLength(3);
    expect(s).toMatchObject({ isStale: true, mode: "compare" });
  });
});

describe("a route of the link that crosses land", () => {
  it("is repaired in the open: the option says so, and the plan can go back to it", async () => {
    const atSea: [number, number][] = [NORTH[0], [47.7, -3.5], NORTH[2]];
    prepareRoute.mockImplementation((waypoints: [number, number][]) =>
      Promise.resolve(
        waypoints[1][0] === 47.68
          ? {
              waypoints: atSea,
              repaired: {
                waypoints: atSea.map(([lat, lon]) => ({ lat, lon })),
                changes: [{ code: "route.leg_retraced", params: { leg: 1 }, message: "" }],
              },
            }
          : { waypoints },
      ),
    );
    const { result } = open(CONTRACT.tracks);
    await waitFor(() => expect(result.current.state.tracks.every((o) => o.passage)).toBe(true));
    const { state } = result.current;
    expect(state.tracks[0].repair?.original).toEqual(NORTH);
    expect(state.tracks[1].repair).toBeUndefined();
    // The plan follows its own option, so the list still says which it is on.
    expect(state.waypoints).toEqual(atSea);
    expect(state.routeRepair?.original).toEqual(NORTH);
  });
});

describe("withCompare", () => {
  it("adds nothing to a planner without a route", () => {
    const sweep = { earliest: "2026-12-23T07:00", latest: "2026-12-23T18:00", intervalHours: 1 };
    expect(withCompare("/plan", { axis: "slots", sweep })).toBe("/plan");
    expect(withCompare("/plan?center=48,-4", { axis: "slots", sweep })).toBe("/plan?center=48,-4");
  });

  it("keeps the rest of the address as it was written", () => {
    expect(withCompare(`${CONTRACT.slots}&motor=4,5.5`, null)).toBe(`${CONTRACT.plan}&motor=4,5.5`);
  });
});
