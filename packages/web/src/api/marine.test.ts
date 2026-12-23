// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { afterEach, beforeEach, describe, it, expect, vi } from "vitest";
import {
  clearMarcCoverageCache,
  clearMarineCache,
  fetchMarine,
  fetchMarineCorridor,
  isCurrentsRelevant,
  isTidesRelevant,
  isWavesRelevant,
  marcMayCover,
  mergeMarcOverlay,
  parseMarcCoverage,
  resetMarcBatchSupport,
  type MarcAtlasBox,
  type MarcOverlay,
} from "./marine";
import type { MarineHourly } from "../types";

function emptyMarine(): MarineHourly {
  return {
    time: ["2026-05-08T00:00", "2026-05-08T01:00", "2026-05-08T02:00"],
    wave_height_m: [null, null, null],
    wave_period_s: [null, null, null],
    wave_direction_deg: [null, null, null],
    current_speed_kn: [null, null, null],
    current_direction_to_deg: [null, null, null],
    tide_height_m: [null, null, null],
  };
}

describe("isCurrentsRelevant", () => {
  it("returns false when null marine data", () => {
    expect(isCurrentsRelevant(null)).toBe(false);
  });

  it("returns false when all currents below 0.3 kt threshold (Mediterranean case)", () => {
    const m = emptyMarine();
    m.current_speed_kn = [0.05, 0.1, 0.2];
    expect(isCurrentsRelevant(m)).toBe(false);
  });

  it("returns true when at least one current reaches 0.3 kt threshold", () => {
    const m = emptyMarine();
    m.current_speed_kn = [0.05, 0.3, 0.2];
    expect(isCurrentsRelevant(m)).toBe(true);
  });

  it("returns true when current is well above threshold (Atlantic tidal pass)", () => {
    const m = emptyMarine();
    m.current_speed_kn = [0.1, 4.5, 3.2];
    expect(isCurrentsRelevant(m)).toBe(true);
  });
});

describe("isTidesRelevant", () => {
  it("returns false when null marine data", () => {
    expect(isTidesRelevant(null)).toBe(false);
  });

  it("returns false when range stays below 0.5 m (Mediterranean case)", () => {
    const m = emptyMarine();
    m.tide_height_m = [-0.15, 0.0, 0.15]; // range = 0.30
    expect(isTidesRelevant(m)).toBe(false);
  });

  it("returns true when range reaches 0.5 m threshold", () => {
    const m = emptyMarine();
    m.tide_height_m = [-0.25, 0.0, 0.25]; // range = 0.50
    expect(isTidesRelevant(m)).toBe(true);
  });

  it("returns true for Atlantic tidal range (several meters)", () => {
    const m = emptyMarine();
    m.tide_height_m = [-3.5, 0.0, 4.0]; // range = 7.5
    expect(isTidesRelevant(m)).toBe(true);
  });

  it("returns false when all tide values are null (no SMOC coverage)", () => {
    expect(isTidesRelevant(emptyMarine())).toBe(false);
  });
});

describe("isWavesRelevant", () => {
  it("returns false when null marine data", () => {
    expect(isWavesRelevant(null)).toBe(false);
  });

  it("returns true as long as any Hs is present", () => {
    const m = emptyMarine();
    m.wave_height_m = [null, 0.3, null];
    expect(isWavesRelevant(m)).toBe(true);
  });

  it("returns false when no Hs anywhere (no Marine coverage)", () => {
    expect(isWavesRelevant(emptyMarine())).toBe(false);
  });
});

function brestMarine(): MarineHourly {
  // Brest, mid-July CEST (+02:00). Three Open-Meteo hours starting at 00:00
  // local. The corresponding UTC instants are 2026-06-30T22:00Z, 23:00Z,
  // 2026-07-01T00:00Z — that's what MARC would return.
  return {
    time: [
      "2026-07-01T00:00",
      "2026-07-01T01:00",
      "2026-07-01T02:00",
    ],
    wave_height_m: [0.5, 0.6, 0.7],
    wave_period_s: [6, 6, 7],
    wave_direction_deg: [270, 270, 280],
    current_speed_kn: [0.05, 0.04, 0.06], // SMOC at Brest port: near-zero
    current_direction_to_deg: [180, 180, 180],
    tide_height_m: [-1.5, 0.0, 1.5], // SMOC MSL reference
  };
}

function brestMarcOverlay(): MarcOverlay {
  // What the MARC endpoint would return for the brestMarine() window. Tide
  // is in MSL (MARC's native output) — the merge step subtracts z0 to derive
  // ZH. Currents are in kn (already converted server-side).
  return {
    covered: true,
    current_source: "marc_finis_250m",
    atlas_resolution_m: 250,
    z0_hydro_m: -3.74,
    times: [
      "2026-06-30T22:00:00+00:00",
      "2026-06-30T23:00:00+00:00",
      "2026-07-01T00:00:00+00:00",
    ],
    tide_height_m: [2.1, 3.5, 5.2],
    current_speed_kn: [0.4, 0.8, 1.2],
    current_direction_to_deg: [90, 95, 100],
  };
}

describe("mergeMarcOverlay", () => {
  it("returns base data unchanged when overlay is null", () => {
    const m = brestMarine();
    const merged = mergeMarcOverlay(m, null);
    expect(merged).toEqual(m);
    expect(merged.tide_height_zh_m).toBeUndefined();
    expect(merged.current_source).toBeUndefined();
  });

  it("returns base data unchanged when covered=false", () => {
    const m = brestMarine();
    const merged = mergeMarcOverlay(m, { covered: false });
    expect(merged).toEqual(m);
    expect(merged.tide_height_zh_m).toBeUndefined();
  });

  it("overrides tide and current at matching hours", () => {
    const merged = mergeMarcOverlay(brestMarine(), brestMarcOverlay());
    expect(merged.tide_height_m).toEqual([2.1, 3.5, 5.2]);
    expect(merged.current_speed_kn).toEqual([0.4, 0.8, 1.2]);
    expect(merged.current_direction_to_deg).toEqual([90, 95, 100]);
  });

  it("populates tide_height_zh_m as MSL minus z0_hydro_m (always ≥ 0 here)", () => {
    const merged = mergeMarcOverlay(brestMarine(), brestMarcOverlay());
    // z0 = -3.74 → ZH = MSL - (-3.74) = MSL + 3.74
    expect(merged.tide_height_zh_m).not.toBeNull();
    const zh = merged.tide_height_zh_m as (number | null)[];
    expect(zh[0]).toBeCloseTo(2.1 + 3.74, 6);
    expect(zh[1]).toBeCloseTo(3.5 + 3.74, 6);
    expect(zh[2]).toBeCloseTo(5.2 + 3.74, 6);
    // ZH heights at Brest are between ~2 m and ~9 m — what charts display.
    for (const v of zh) expect(v).not.toBeNull();
    expect(Math.min(...(zh as number[]))).toBeGreaterThan(0);
  });

  it("propagates current_source, marc_resolution_m, z0_hydro_m on the result", () => {
    const merged = mergeMarcOverlay(brestMarine(), brestMarcOverlay());
    expect(merged.current_source).toBe("marc_finis_250m");
    expect(merged.marc_resolution_m).toBe(250);
    expect(merged.z0_hydro_m).toBeCloseTo(-3.74, 6);
  });

  it("leaves SMOC values intact at unmatched hours (overlay shorter than OM)", () => {
    const m = brestMarine();
    const partial: MarcOverlay = {
      covered: true,
      current_source: "marc_finis_250m",
      atlas_resolution_m: 250,
      z0_hydro_m: -3.74,
      // Only the first OM hour matches a MARC sample.
      times: ["2026-06-30T22:00:00+00:00"],
      tide_height_m: [2.1],
      current_speed_kn: [0.4],
      current_direction_to_deg: [90],
    };
    const merged = mergeMarcOverlay(m, partial);
    expect(merged.tide_height_m[0]).toBe(2.1);
    // Index 1 and 2 keep SMOC values.
    expect(merged.tide_height_m[1]).toBe(0.0);
    expect(merged.tide_height_m[2]).toBe(1.5);
    // ZH array sized like OM, with nulls at unmatched hours.
    const zh = merged.tide_height_zh_m as (number | null)[];
    expect(zh[0]).toBeCloseTo(2.1 + 3.74, 6);
    expect(zh[1]).toBeNull();
    expect(zh[2]).toBeNull();
  });

  // BSH and the Copernicus atlases carry u and v only: the overlay comes
  // without a height, and the current must be merged all the same.
  function cuxhavenOverlay(): MarcOverlay {
    return {
      covered: true,
      current_source: "bsh_ausalt_90m",
      atlas_resolution_m: 90,
      z0_hydro_m: null,
      times: brestMarcOverlay().times,
      current_speed_kn: [3.7, 2.7, 0.9],
      current_direction_to_deg: [140, 145, 161],
    };
  }

  it("merges the current of an atlas that carries no height", () => {
    const m = brestMarine();
    const merged = mergeMarcOverlay(m, cuxhavenOverlay());
    expect(merged.current_speed_kn).toEqual([3.7, 2.7, 0.9]);
    expect(merged.current_direction_to_deg).toEqual([140, 145, 161]);
    expect(merged.current_source).toBe("bsh_ausalt_90m");
    expect(merged.marc_resolution_m).toBe(90);
    // The height stays Open-Meteo's, around mean sea level: no chart datum.
    expect(merged.tide_height_m).toEqual(m.tide_height_m);
    expect(merged.tide_height_zh_m).toBeUndefined();
  });

  it("merges the height of an atlas that has no current here, without lending it its name", () => {
    const m = brestMarine();
    const overlay = brestMarcOverlay();
    delete overlay.current_speed_kn;
    delete overlay.current_direction_to_deg;
    const merged = mergeMarcOverlay(m, overlay);
    expect(merged.tide_height_m).toEqual([2.1, 3.5, 5.2]);
    expect(merged.tide_height_zh_m).toBeDefined();
    expect(merged.current_speed_kn).toEqual(m.current_speed_kn);
    // The current is still the global model's: naming the atlas would lie.
    expect(merged.current_source).toBeUndefined();
    expect(merged.marc_resolution_m).toBeUndefined();
  });

  it("gives no chart-datum series when the atlas has a height but no datum", () => {
    const merged = mergeMarcOverlay(brestMarine(), { ...brestMarcOverlay(), z0_hydro_m: null });
    expect(merged.tide_height_m).toEqual([2.1, 3.5, 5.2]);
    expect(merged.tide_height_zh_m).toBeUndefined();
  });
});

describe("an overlay that knows the current but not the height", () => {
  beforeEach(() => {
    clearMarineCache();
    clearMarcCoverageCache();
    resetMarcBatchSupport();
  });
  afterEach(() => vi.unstubAllGlobals());

  const overlay = (): MarcOverlay => ({
    covered: true,
    current_source: "marc_sudbzh_250m",
    atlas_resolution_m: 250,
    times: ["2026-06-30T22:00:00+00:00"],
    current_speed_kn: [1.4],
    current_direction_to_deg: [90],
    unknown: { zone: null, reason: "no_healthy_cell", fields: ["tide"] },
  });

  function stub() {
    const json = (body: unknown) => new Response(JSON.stringify(body), { status: 200 });
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/coverage")) {
        return json({ atlases: [{ name: "SUDBZH", source: "marc", bbox: [46.8, -4.1, 47.8, -2.1] }] });
      }
      if (url.includes("/batch")) return json({ overlays: [overlay()] });
      if (url.includes("/marine/marc")) return json(overlay());
      return json({
        hourly: {
          time: ["2026-07-01T00:00"],
          ocean_current_velocity: [0.2],
          ocean_current_direction: [10],
          sea_level_height_msl: [2.4],
        },
      });
    }));
  }

  it.each([
    ["on a spot", () => fetchMarine(46.95, -3.9)],
    ["on a corridor", async () => (await fetchMarineCorridor([{ lat: 46.95, lon: -3.9 }]))[0]],
  ])("keeps the current and blanks the height, %s", async (_, read) => {
    stub();
    const m = (await read())!;
    expect(m.current_speed_kn).toEqual([1.4]);
    expect(m.current_source).toBe("marc_sudbzh_250m");
    expect(m.current_unknown).toBeUndefined();
    // Not Open-Meteo's height either: no source is trusted there.
    expect(m.tide_height_m).toEqual([null]);
  });
});

describe("an overlay that knows the height but not the current (a harbour basin)", () => {
  beforeEach(() => {
    clearMarineCache();
    clearMarcCoverageCache();
    resetMarcBatchSupport();
  });
  afterEach(() => vi.unstubAllGlobals());

  it("shows the atlas height above chart datum and withholds the current", async () => {
    const json = (body: unknown) => new Response(JSON.stringify(body), { status: 200 });
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/coverage")) return json({ atlases: [MED_BOX] });
      if (url.includes("/marine/marc")) {
        return json({
          covered: true,
          atlas_resolution_m: null,
          z0_hydro_m: -2.9,
          times: ["2026-06-30T22:00:00+00:00"],
          tide_height_m: [1.3],
          unknown: { zone: null, reason: "model_edge", fields: ["current"] },
        });
      }
      return json({
        hourly: { time: ["2026-07-01T00:00"], ocean_current_velocity: [0.2], sea_level_height_msl: [2.4] },
      });
    }));
    const m = (await fetchMarine(47.65, -5.5))!;
    expect(m.tide_height_zh_m![0]).toBeCloseTo(4.2, 6);
    expect(m.current_speed_kn).toEqual([null]);
    expect(m.current_unknown?.reason).toBe("model_edge");
  });
});

describe("atlases that do not answer", () => {
  beforeEach(() => {
    clearMarineCache();
    clearMarcCoverageCache();
    resetMarcBatchSupport();
    vi.useFakeTimers({ toFake: ["Date"] });
  });
  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  /** Every call answers but the overlay's, down until `up()` says otherwise. */
  function stub(fail: () => Promise<Response>) {
    let down = true;
    const json = (body: unknown) => new Response(JSON.stringify(body), { status: 200 });
    const answer: MarcOverlay = {
      covered: true,
      current_source: "marc_finis_250m",
      atlas_resolution_m: 250,
      times: ["2026-06-30T22:00:00+00:00"],
      current_speed_kn: [5.9],
      current_direction_to_deg: [340],
    };
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/coverage")) return json({ atlases: [MED_BOX] });
      if (url.includes("/marine/marc")) {
        if (down) return fail();
        return json(url.includes("/batch") ? { overlays: [answer] } : answer);
      }
      return json({
        hourly: { time: ["2026-07-01T00:00"], ocean_current_velocity: [0.2], sea_level_height_msl: [1] },
      });
    }));
    return { up: () => { down = false; } };
  }

  const AT = { lat: 47.9, lon: -5.3 };
  const readers = {
    spot: () => fetchMarine(AT.lat, AT.lon),
    corridor: async () => (await fetchMarineCorridor([AT]))[0],
  };
  const failures = {
    "an error": async () => new Response("", { status: 503 }),
    "a dead link": async () => Promise.reject(new TypeError("Failed to fetch")),
  };

  for (const [who, read] of Object.entries(readers)) {
    for (const [what, fail] of Object.entries(failures)) {
      it(`says so on ${what}, then asks again a minute later (${who})`, async () => {
        const server = stub(fail);
        const first = (await read())!;
        expect(first.atlas_unreachable).toBe(true);
        expect(isCurrentsRelevant(first)).toBe(true);
        server.up();
        vi.setSystemTime(Date.now() + 61_000);
        const second = (await read())!;
        expect(second.atlas_unreachable).toBeUndefined();
        expect(second.current_speed_kn).toEqual([5.9]);
      });
    }
  }

  it("says nothing where no atlas could answer", async () => {
    stub(failures["an error"]);
    const m = (await fetchMarine(42.5, 5.0))!;
    expect(m.atlas_unreachable).toBeUndefined();
  });
});

describe("isTidesRelevant with MARC ZH", () => {
  it("uses ZH series when present (linear shift, same range)", () => {
    const m = emptyMarine();
    m.tide_height_m = [-1, 0, 1];
    m.tide_height_zh_m = [2.0, 3.0, 4.0]; // same range = 2.0
    expect(isTidesRelevant(m)).toBe(true);
  });

  it("returns false when ZH range below threshold (Mediterranean MARC zone hypothetical)", () => {
    const m = emptyMarine();
    m.tide_height_zh_m = [1.0, 1.1, 1.2]; // range = 0.20, below 0.5 m
    expect(isTidesRelevant(m)).toBe(false);
  });
});

// ── MARC coverage and the corridor batch ─────────────────────────────────────

const MED_BOX: MarcAtlasBox = {
  // Deliberately nowhere near the Mediterranean: the audit measured 14 MARC
  // answers out of 14 saying `covered: false` on a Corsican leg.
  name: "FINIS",
  source: "marc",
  bbox: [47.5, -6.0, 49.0, -3.5],
};

describe("parseMarcCoverage", () => {
  it("reads the documented body", () => {
    expect(parseMarcCoverage({ atlases: [MED_BOX] })).toEqual([MED_BOX]);
  });

  it("accepts an empty list, which is a real answer", () => {
    // A Space that booted without the atlas dataset. Nothing to ask.
    expect(parseMarcCoverage({ atlases: [] })).toEqual([]);
  });

  it("rejects a body that is not the documented shape", () => {
    // The caller then falls back to asking MARC, point by point, as before.
    expect(parseMarcCoverage(null)).toBeNull();
    expect(parseMarcCoverage("Not Found")).toBeNull();
    expect(parseMarcCoverage({})).toBeNull();
    expect(parseMarcCoverage({ atlases: {} })).toBeNull();
  });

  it("drops an unreadable entry instead of the whole answer", () => {
    // One atlas we cannot read is no reason to spend a request on every point
    // of every other one. Dropping it can only make the client ask more.
    const body = {
      atlases: [
        { name: "X", source: "marc" },
        { name: "Y", source: "marc", bbox: [1, 2, 3] },
        { name: "Z", source: "marc", bbox: [1, 2, 3, "4"] },
        { name: "W", source: "marc", bbox: [9, 2, 1, 4] },
        MED_BOX,
      ],
    };
    expect(parseMarcCoverage(body)).toEqual([MED_BOX]);
  });

  it("reads the exact tiles when the entry carries them", () => {
    const withCells = {
      ...MED_BOX,
      cells: [
        [47.5, -6.0, 48.0, -5.0],
        [48.0, -5.0, 49.0, -3.5],
      ],
    };
    expect(parseMarcCoverage({ atlases: [withCells] })).toEqual([withCells]);
  });

  it("keeps the bbox in charge when the tiles are unreadable", () => {
    const parsed = parseMarcCoverage({
      atlases: [{ ...MED_BOX, cells: [[1, 2, 3], "nope"] }],
    });
    expect(parsed).toEqual([MED_BOX]);
    expect(parsed![0].cells).toBeUndefined();
  });

  it("keeps only the readable tiles of a partly broken list", () => {
    const parsed = parseMarcCoverage({
      atlases: [{ ...MED_BOX, cells: [[47.5, -6.0, 48.0, -5.0], [1, 2, 3]] }],
    });
    expect(parsed![0].cells).toEqual([[47.5, -6.0, 48.0, -5.0]]);
  });
});

describe("marcMayCover", () => {
  it("says yes inside a box", () => {
    expect(marcMayCover(48.3, -4.5, [MED_BOX])).toBe(true);
  });

  it("says no outside every box", () => {
    expect(marcMayCover(42.1, 6.9, [MED_BOX])).toBe(false);
  });

  it("includes the edges, the boxes being widened server-side already", () => {
    expect(marcMayCover(47.5, -6.0, [MED_BOX])).toBe(true);
    expect(marcMayCover(49.0, -3.5, [MED_BOX])).toBe(true);
  });

  it("asks when coverage is unknown, which is the old behaviour", () => {
    expect(marcMayCover(42.1, 6.9, null)).toBe(true);
  });

  it("asks nothing when the server publishes no atlas at all", () => {
    expect(marcMayCover(48.3, -4.5, [])).toBe(false);
  });

  // MARC's ATLNE bbox spans [39.98, -20.03] to [64.99, 15.00]: it swallows the
  // whole western Mediterranean while holding no tile there. The bbox alone
  // would send every Corsican corridor point back to MARC for nothing.
  const ATLNE: MarcAtlasBox = {
    name: "ATLNE",
    source: "marc",
    bbox: [39.98, -20.03, 64.99, 15.0],
    cells: [
      [47.0, -6.0, 51.0, 0.0],
      [43.0, -3.0, 47.0, 0.0],
    ],
  };

  it("tests the tiles, not the bbox, when the entry carries them", () => {
    // Corsica: inside the bbox, outside every tile.
    expect(marcMayCover(42.1, 6.9, [ATLNE])).toBe(false);
    // Iroise: inside a tile.
    expect(marcMayCover(48.3, -4.5, [ATLNE])).toBe(true);
  });

  it("falls back to the bbox for an entry without tiles", () => {
    const noCells: MarcAtlasBox = { name: ATLNE.name, source: ATLNE.source, bbox: ATLNE.bbox };
    expect(marcMayCover(42.1, 6.9, [noCells])).toBe(true);
  });

  it("still covers a point any single atlas covers", () => {
    expect(marcMayCover(48.3, -4.5, [MED_BOX, ATLNE])).toBe(true);
  });
});

describe("fetchMarineCorridor", () => {
  /** One Open-Meteo Marine element: three hours, one usable wave height. */
  function omPoint(waveHeight: number) {
    return {
      hourly: {
        time: ["2026-05-08T00:00", "2026-05-08T01:00", "2026-05-08T02:00"],
        wave_height: [waveHeight, waveHeight, waveHeight],
        ocean_current_velocity: [1.852, 1.852, 1.852],
      },
    };
  }

  interface Calls {
    marine: string[];
    /** Per-point GET /marine/marc, the path the batch route replaces. */
    marc: string[];
    /** One entry per POST /marine/marc/batch: the points it carried. */
    batch: [number, number][][];
    coverage: number;
  }

  interface StubOpts {
    /** Status of the batch route. 404 is a Space that predates it. */
    batchStatus?: number;
    /** Body of a 200 batch answer. Defaults to one uncovered overlay per point. */
    batchBody?: (points: [number, number][]) => unknown;
  }

  /** Stubs fetch and records what was asked of whom. */
  function stubFetch(
    coverage: { status: number; body?: unknown },
    points: number,
    opts: StubOpts = {},
  ): Calls {
    const calls: Calls = { marine: [], marc: [], batch: [], coverage: 0 };
    vi.stubGlobal("fetch", async (input: string, init?: RequestInit) => {
      const url = String(input);
      if (url.includes("/marine/marc/coverage")) {
        calls.coverage += 1;
        return {
          ok: coverage.status === 200,
          status: coverage.status,
          json: async () => coverage.body,
        };
      }
      if (url.includes("/marine/marc/batch")) {
        const sent = JSON.parse(String(init?.body ?? "{}")) as {
          points: [number, number][];
        };
        calls.batch.push(sent.points);
        const status = opts.batchStatus ?? 200;
        return {
          ok: status >= 200 && status < 300,
          status,
          json: async () =>
            opts.batchBody
              ? opts.batchBody(sent.points)
              : { overlays: sent.points.map(() => ({ covered: false })) },
        };
      }
      if (url.includes("/marine/marc")) {
        calls.marc.push(url);
        return { ok: true, status: 200, json: async () => ({ covered: false }) };
      }
      calls.marine.push(url);
      return {
        ok: true,
        status: 200,
        json: async () => Array.from({ length: points }, (_, i) => omPoint(0.5 + i / 10)),
      };
    });
    return calls;
  }

  const MED_CORRIDOR = [
    { lat: 41.903, lon: 6.284 },
    { lat: 42.006, lon: 6.609 },
    { lat: 42.109, lon: 6.934 },
    { lat: 42.212, lon: 7.257 },
  ];

  beforeEach(() => {
    clearMarineCache();
    clearMarcCoverageCache();
    resetMarcBatchSupport();
    vi.stubGlobal("localStorage", {
      getItem: () => null,
      setItem: () => {},
      removeItem: () => {},
    });
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("asks Open-Meteo once for the whole corridor", async () => {
    const calls = stubFetch({ status: 200, body: { atlases: [MED_BOX] } }, 4);
    const out = await fetchMarineCorridor(MED_CORRIDOR);
    expect(calls.marine).toHaveLength(1);
    // Coordinates travel comma-separated, in order, latitudes and longitudes
    // in parallel lists — the same shape the wind corridor uses.
    // Half a cell north-east of each point: see MARINE_GRID_SHIFT_DEG.
    expect(calls.marine[0]).toContain("latitude=41.94467,42.04767,42.15067,42.25367&");
    expect(calls.marine[0]).toContain("longitude=6.32567,6.65067,6.97567,7.29867&");
    expect(out).toHaveLength(4);
    expect(out.every((m) => m !== null)).toBe(true);
    // Order preserved: element k of the answer belongs to coordinate k.
    expect(out[0]!.wave_height_m[0]).toBe(0.5);
    expect(out[3]!.wave_height_m[0]).toBeCloseTo(0.8);
  });

  it("converts currents from km/h to knots, like the single-point path", async () => {
    // 1.852 km/h is exactly one knot.
    stubFetch({ status: 200, body: { atlases: [MED_BOX] } }, 1);
    const out = await fetchMarineCorridor(MED_CORRIDOR.slice(0, 1));
    expect(out[0]!.current_speed_kn[0]).toBeCloseTo(1);
  });

  it("skips MARC entirely outside every atlas", async () => {
    const calls = stubFetch({ status: 200, body: { atlases: [MED_BOX] } }, 4);
    await fetchMarineCorridor(MED_CORRIDOR);
    // The measured case: 14 calls for 14 answers that could not carry data.
    expect(calls.marc).toEqual([]);
    expect(calls.coverage).toBe(1);
  });

  it("asks MARC once for the whole corridor inside an atlas", async () => {
    const calls = stubFetch({ status: 200, body: { atlases: [MED_BOX] } }, 2);
    await fetchMarineCorridor([
      { lat: 48.3, lon: -4.5 },
      { lat: 48.4, lon: -4.6 },
    ]);
    expect(calls.batch).toEqual([
      [
        [48.3, -4.5],
        [48.4, -4.6],
      ],
    ]);
    expect(calls.marc).toEqual([]);
  });

  it("asks MARC while Open-Meteo is still answering, not once it has", async () => {
    // The overlays depend on the coverage alone. They used to wait for the
    // forecast, so on a slow link a plan paid the two requests in a row.
    const calls = stubFetch({ status: 200, body: { atlases: [MED_BOX] } }, 2);
    const answer = globalThis.fetch as unknown as (
      input: string,
      init?: RequestInit,
    ) => Promise<Response>;
    let release!: () => void;
    const held = new Promise<void>((resolve) => {
      release = resolve;
    });
    vi.stubGlobal("fetch", async (input: string, init?: RequestInit) => {
      // Open-Meteo is held back; everything under /marine/marc answers.
      if (!String(input).includes("/marine/marc")) await held;
      return answer(input, init);
    });

    const pending = fetchMarineCorridor([
      { lat: 48.3, lon: -4.5 },
      { lat: 48.4, lon: -4.6 },
    ]);
    await vi.waitFor(() => expect(calls.batch).toHaveLength(1));
    expect(calls.marine).toEqual([]);

    release();
    const out = await pending;
    expect(calls.marine).toHaveLength(1);
    expect(out.every((p) => p !== null)).toBe(true);
  });

  it("asks every point when the coverage endpoint is missing, but in one batch", async () => {
    // A Space deployed before the coverage route exists answers 404, so every
    // point is a candidate again. That is one batch, not one call per point.
    const calls = stubFetch({ status: 404 }, 4);
    await fetchMarineCorridor(MED_CORRIDOR);
    expect(calls.batch).toHaveLength(1);
    expect(calls.batch[0]).toHaveLength(4);
    expect(calls.marc).toEqual([]);
  });

  it("does the same on a malformed coverage body", async () => {
    const calls = stubFetch({ status: 200, body: { oops: true } }, 4);
    await fetchMarineCorridor(MED_CORRIDOR);
    expect(calls.batch).toHaveLength(1);
    expect(calls.batch[0]).toHaveLength(4);
  });

  it("asks the coverage endpoint once per session, not once per point", async () => {
    const calls = stubFetch({ status: 200, body: { atlases: [MED_BOX] } }, 4);
    await fetchMarineCorridor(MED_CORRIDOR);
    clearMarineCache();
    await fetchMarineCorridor(MED_CORRIDOR);
    expect(calls.coverage).toBe(1);
    expect(calls.marine).toHaveLength(2);
  });

  it("serves a second plan over the same route from cache, no request at all", async () => {
    const calls = stubFetch({ status: 200, body: { atlases: [MED_BOX] } }, 4);
    await fetchMarineCorridor(MED_CORRIDOR);
    const again = await fetchMarineCorridor(MED_CORRIDOR);
    expect(calls.marine).toHaveLength(1);
    expect(again.every((m) => m !== null)).toBe(true);
  });

  it("asks once for two corridor points in the same grid cell", async () => {
    const calls = stubFetch({ status: 200, body: { atlases: [MED_BOX] } }, 1);
    const out = await fetchMarineCorridor([
      { lat: 42.10001, lon: 6.9 },
      { lat: 42.10002, lon: 6.9 },
    ]);
    expect(calls.marine[0]).toMatch(/latitude=[\d.]+&/);
    expect(out[0]).toBe(out[1]);
  });

  it("returns nulls rather than throwing when Open-Meteo refuses", async () => {
    vi.stubGlobal("fetch", async (input: string) => {
      if (String(input).includes("coverage")) {
        return { ok: true, status: 200, json: async () => ({ atlases: [] }) };
      }
      return { ok: false, status: 429, json: async () => ({}) };
    });
    expect(await fetchMarineCorridor(MED_CORRIDOR)).toEqual([null, null, null, null]);
  });

  it("skips MARC on a bbox that swallows the route but holds no tile there", async () => {
    // ATLNE's bbox reaches the Balearics; its tiles stop at the Bay of Biscay.
    const atlne: MarcAtlasBox = {
      name: "ATLNE",
      source: "marc",
      bbox: [39.98, -20.03, 64.99, 15.0],
      cells: [[43.0, -6.0, 51.0, 0.0]],
    };
    const calls = stubFetch({ status: 200, body: { atlases: [atlne] } }, 4);
    await fetchMarineCorridor(MED_CORRIDOR);
    expect(calls.marc).toEqual([]);
  });

  it("still asks on the same bbox when the entry carries no tile list", async () => {
    // The contract before `cells` existed: the bbox is all we have, so we ask.
    const calls = stubFetch(
      {
        status: 200,
        body: { atlases: [{ name: "ATLNE", source: "marc", bbox: [39.98, -20.03, 64.99, 15.0] }] },
      },
      4,
    );
    await fetchMarineCorridor(MED_CORRIDOR);
    expect(calls.batch).toHaveLength(1);
    expect(calls.batch[0]).toHaveLength(4);
  });

  it("porte la fenetre et le pas dans le corps du lot", async () => {
    let body: Record<string, unknown> = {};
    vi.stubGlobal("fetch", async (input: string, init?: RequestInit) => {
      const url = String(input);
      if (url.includes("/coverage")) {
        return { ok: false, status: 404, json: async () => ({}) };
      }
      if (url.includes("/marine/marc/batch")) {
        body = JSON.parse(String(init?.body ?? "{}")) as Record<string, unknown>;
        return {
          ok: true,
          status: 200,
          json: async () => ({
            overlays: (body.points as unknown[]).map(() => ({ covered: false })),
          }),
        };
      }
      return { ok: true, status: 200, json: async () => [omPoint(0.5)] };
    });
    await fetchMarineCorridor(MED_CORRIDOR.slice(0, 1));
    expect(body.step_minutes).toBe(60);
    expect(String(body.start)).toMatch(/^\d{4}-\d{2}-\d{2}T/);
    expect(Date.parse(String(body.end)) - Date.parse(String(body.start))).toBe(
      7 * 24 * 3600 * 1000,
    );
  });

  it("fusionne chaque reponse du lot dans le point qui lui correspond", async () => {
    // Deux points couverts, un seul rendu couvert par le serveur : la maree
    // MARC doit atterrir sur le second et pas sur le premier.
    const calls = stubFetch({ status: 404 }, 2, {
      batchBody: (points) => ({
        overlays: points.map((_, k) =>
          k === 1
            ? {
                covered: true,
                z0_hydro_m: -3.74,
                // omPoint parle en heure de Paris : le 8 mai a 00:00 CEST,
                // c'est 22:00Z la veille.
                times: [
                  "2026-05-07T22:00:00+00:00",
                  "2026-05-07T23:00:00+00:00",
                  "2026-05-08T00:00:00+00:00",
                ],
                tide_height_m: [3.1, 3.2, 3.3],
                current_speed_kn: [0.4, 0.5, 0.6],
                current_direction_to_deg: [90, 90, 90],
              }
            : { covered: false },
        ),
      }),
    });
    const out = await fetchMarineCorridor([
      { lat: 48.3, lon: -4.5 },
      { lat: 48.4, lon: -4.6 },
    ]);
    expect(calls.batch).toHaveLength(1);
    expect(out[0]!.tide_height_zh_m).toBeUndefined();
    expect(out[0]!.current_speed_kn[0]).toBeCloseTo(1); // SMOC, intact
    expect(out[1]!.tide_height_zh_m![0]).toBeCloseTo(3.1 + 3.74);
    expect(out[1]!.current_speed_kn[0]).toBeCloseTo(0.4);
  });

  it("remplit le cache par point depuis la reponse du lot", async () => {
    const calls = stubFetch({ status: 404 }, 2);
    const route = [
      { lat: 48.3, lon: -4.5 },
      { lat: 48.4, lon: -4.6 },
    ];
    await fetchMarineCorridor(route);
    await fetchMarineCorridor(route);
    // Le second calcul ne redemande rien, ni la meteo marine ni MARC.
    expect(calls.marine).toHaveLength(1);
    expect(calls.batch).toHaveLength(1);
  });

  it("revient au point par point quand la route de lot n'existe pas, une seule fois", async () => {
    const calls = stubFetch({ status: 404 }, 4, { batchStatus: 404 });
    await fetchMarineCorridor(MED_CORRIDOR);
    expect(calls.batch).toHaveLength(1);
    expect(calls.marc).toHaveLength(4);

    // Le verdict est retenu : le corridor suivant part directement en GET.
    clearMarineCache();
    await fetchMarineCorridor(MED_CORRIDOR);
    expect(calls.batch).toHaveLength(1);
    expect(calls.marc).toHaveLength(8);
  });

  it("fait de meme sur un 405", async () => {
    const calls = stubFetch({ status: 404 }, 4, { batchStatus: 405 });
    await fetchMarineCorridor(MED_CORRIDOR);
    expect(calls.marc).toHaveLength(4);
  });

  it("garde les donnees Open-Meteo quand le lot echoue autrement", async () => {
    // 500 n'est pas un verdict sur la route : pas de repli, pas de recouvrement
    // MARC, mais le corridor garde ses vagues et ses courants SMOC.
    const calls = stubFetch({ status: 404 }, 4, { batchStatus: 500 });
    const out = await fetchMarineCorridor(MED_CORRIDOR);
    expect(calls.marc).toEqual([]);
    expect(out.every((m) => m !== null)).toBe(true);
    expect(out[0]!.wave_height_m[0]).toBe(0.5);
  });

  it("rejette un lot dont la longueur ne correspond pas aux points envoyes", async () => {
    // Un decalage collerait la maree d'un point sur la position d'un autre.
    const calls = stubFetch({ status: 404 }, 4, {
      batchBody: () => ({ overlays: [{ covered: true }] }),
    });
    const out = await fetchMarineCorridor(MED_CORRIDOR);
    expect(calls.marc).toEqual([]);
    expect(out.every((m) => m !== null)).toBe(true);
    expect(out[0]!.tide_height_zh_m).toBeUndefined();
  });

  it("ne demande rien du tout quand aucun point n'est couvert", async () => {
    const calls = stubFetch({ status: 200, body: { atlases: [MED_BOX] } }, 4);
    await fetchMarineCorridor(MED_CORRIDOR);
    expect(calls.batch).toEqual([]);
    expect(calls.marc).toEqual([]);
  });

  it("returns an empty result for an empty corridor without asking anything", async () => {
    const calls = stubFetch({ status: 200, body: { atlases: [] } }, 0);
    expect(await fetchMarineCorridor([])).toEqual([]);
    expect(calls.marine).toEqual([]);
    expect(calls.coverage).toBe(0);
  });
});

describe("a spot beside a pass its source reads too low", () => {
  beforeEach(() => {
    clearMarineCache();
    clearMarcCoverageCache();
  });
  afterEach(() => vi.unstubAllGlobals());

  // The server answers without the field, as one deployed before it does.
  function stub(overlay: Partial<MarcOverlay>) {
    const json = (body: unknown) => new Response(JSON.stringify(body), { status: 200 });
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/coverage")) return json({ atlases: [{ name: "X", source: "marc", bbox: [40, -12, 62, 10] }] });
      if (url.includes("/marine/marc")) {
        return json({ covered: true, times: ["2026-06-30T22:00:00+00:00"], current_speed_kn: [0.1], current_direction_to_deg: [90], ...overlay });
      }
      return json({ hourly: { time: ["2026-07-01T00:00"], ocean_current_velocity: [0.2], ocean_current_direction: [10], sea_level_height_msl: [2.4] } });
    }));
  }

  it("keeps the values, names the pass, and keeps the currents tab on 0.1 kt", async () => {
    stub({ current_source: "marc_sudbzh_250m", atlas_resolution_m: 250 });
    const m = (await fetchMarine(47.64, -3.21))!;
    expect(m.current_speed_kn).toEqual([0.1]);
    expect(m.underestimated).toMatchObject({ zone: "Barre d'Étel", max_spring_kt: 6 });
    expect(m.tidal_gap).toBeUndefined();
    expect(isCurrentsRelevant(m)).toBe(true);
  });

  it("keeps the global model's current where the pass allows it, with the published figure", async () => {
    // Tarifa: the value has no source label, and was withheld for it.
    stub({ covered: false });
    const m = (await fetchMarine(35.95, -5.6))!;
    expect(m.current_unknown).toBeUndefined();
    expect(m.current_speed_kn[0]).toBeGreaterThan(0);
    expect(m.tidal_gap).toMatchObject({ kind: "pass", max_spring_kt: 4 });
  });

  it("warns at a pass the global model reads too low", async () => {
    stub({ covered: false });
    const m = (await fetchMarine(47.276, -1.882))!;
    expect(m.underestimated?.zone).toMatch(/Cordemais/);
  });

  it("still withholds the global model at a pass it is not allowed at", async () => {
    stub({ covered: false });
    expect((await fetchMarine(67.2303, 14.6164))!.current_unknown).toBeDefined(); // Saltstraumen
  });

  it("quotes the measured pass rather than the vaguer gap", async () => {
    // Grey Dogs, 5 km from Corryvreckan.
    stub({ current_source: "cmems_nws_1500m", atlas_resolution_m: 1500 });
    const m = (await fetchMarine(56.2008, -5.6944))!;
    expect(m.underestimated?.zone).toMatch(/Grey Dogs/);
    expect(m.tidal_gap).toBeUndefined();
  });

  it.each([
    // Withheld already: a coarse atlas that sets the wrong way at the pass.
    ["unknown", 51.735, -5.259, "marc_atlne_2000m", "current_unknown"],
    // Off Kintyre the atlas holds 91 % of the race: only the gap warns.
    ["a tidal gap", 55.3, -5.8, "cmems_nws_1500m", "tidal_gap"],
  ] as const)("leaves the message to %s", async (_, lat, lon, source, field) => {
    stub({ current_source: source, atlas_resolution_m: source === "cmems_nws_1500m" ? 1500 : 2000 });
    const m = (await fetchMarine(lat, lon))!;
    expect(m[field]).toBeDefined();
    expect(m.underestimated).toBeUndefined();
  });
});

describe("what the server says of a current's trust", () => {
  const ATLAS = { name: "X", source: "marc", bbox: [40, -12, 62, 10] };
  const TRUST = { place: "Raz de Sein", basis: "published", speed: { level: "good", error_pct: 20 }, timing: { level: "fair" } };
  let asked: string[];
  beforeEach(() => {
    clearMarineCache();
    clearMarcCoverageCache();
    asked = [];
  });
  afterEach(() => vi.unstubAllGlobals());

  function stub(overlay: Partial<MarcOverlay> | "down", atlases: unknown[] = [ATLAS]) {
    const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      asked.push(url);
      if (url.includes("/coverage")) return json({ atlases });
      if (url.includes("/marine/marc")) return overlay === "down" ? json({}, 503) : json(overlay);
      return json({ hourly: { time: ["2026-07-01T00:00"], ocean_current_velocity: [3], ocean_current_direction: [10], sea_level_height_msl: [2.4] } });
    }));
  }
  const covered = { covered: true, times: ["2026-06-30T22:00:00+00:00"], current_speed_kn: [3], current_direction_to_deg: [90], current_source: "shom_c2d_560_sein" };

  it("is carried with an atlas, and with the revision of the atlases", async () => {
    stub({ ...covered, confidence: TRUST, atlas_version: "2026-12" });
    const m = (await fetchMarine(48.2, -5.2))!;
    expect(m.confidence).toEqual({ place: "Raz de Sein", speed: { level: "good", errorPct: 20 }, timing: { level: "fair" } });
    expect(m.atlas_version).toBe("2026-12");
  });

  it("is carried with the global model too, whose value stays", async () => {
    stub({ covered: false, confidence: { speed: { level: "poor" } } });
    const m = (await fetchMarine(46, -8))!;
    expect(m.confidence).toEqual({ speed: { level: "poor" } });
    expect(m.current_speed_kn[0]).toBeCloseTo(3 / 1.852);
  });

  it("is asked for outside every atlas as well, and its silence costs nothing", async () => {
    stub({ covered: false, confidence: { speed: { level: "good" } } }, []);
    expect((await fetchMarine(35.9, 14.5))!.confidence).toEqual({ speed: { level: "good" } });
    clearMarineCache();
    stub("down", []);
    const m = (await fetchMarine(35.9, 14.5))!;
    expect(m.confidence).toBeUndefined();
    expect(m.current_speed_kn[0]).toBeCloseTo(3 / 1.852);
    // Nothing was lost, so nothing is said.
    expect(m.atlas_unreachable).toBeFalsy();
  });

  it("comes back from the cache with the series", async () => {
    stub({ ...covered, confidence: TRUST });
    await fetchMarine(48.2, -5.2);
    const before = asked.length;
    expect((await fetchMarine(48.2, -5.2))!.confidence?.place).toBe("Raz de Sein");
    expect(asked.length).toBe(before);
  });

  it("keeps the supposed gap where the speed was not assessed, or was found under the reference", async () => {
    // Mull of Kintyre: a coarse atlas beside a listed pass.
    const kintyre = { ...covered, current_source: "cmems_nws_1500m", atlas_resolution_m: 1500 };
    const cases = [
      [undefined, true],
      [{ level: "good" }, false],
      [{ level: "good", under: true }, false],
      [{ level: "fair" }, false],
      [{ level: "fair", under: true }, true],
      [{ level: "poor" }, false],
      [{ level: "poor", under: true }, true],
    ] as const;
    for (const [speed, warned] of cases) {
      clearMarineCache();
      stub({ ...kintyre, ...(speed ? { confidence: { speed } } : {}) });
      expect((await fetchMarine(55.3, -5.8))!.tidal_gap != null).toBe(warned);
    }
  });

  it("gives no value where the server says its source barely sees the current", async () => {
    stub({ covered: false, unknown: { zone: "Cordemais", reason: "too_weak", fields: ["current"], source: "openmeteo_smoc", max_spring_kt: 6 } });
    const m = (await fetchMarine(46, -8))!;
    expect(m.current_speed_kn).toEqual([null]);
    expect(m.tide_height_m).toEqual([2.4]);
    expect(m.current_unknown).toMatchObject({ reason: "too_weak", zone: "Cordemais", max_spring_kt: 6 });
  });
});

// Open-Meteo declares the grid of its Météo-France marine models half a cell
// too far north and east. The stub follows its rule (nearest cell of the
// declared grid) and answers, as the wave height, the node really read.
describe("the marine cell read", () => {
  const HALF_CELL = 1 / 24;
  const nodeCode = (lat: number, lon: number) => Math.round(lat * 12) * 10_000 + Math.round(lon * 12);

  function stubMarine(declaredShift: number, step = 1 / 12): string[] {
    const asked: string[] = [];
    vi.stubGlobal("fetch", async (input: string) => {
      const url = new URL(String(input), "https://x.test");
      const answer = (body: unknown) => ({ ok: true, status: 200, json: async () => body });
      if (url.pathname.includes("/marine/marc")) return answer({ atlases: [] });
      asked.push(url.href);
      const lats = url.searchParams.get("latitude")!.split(",").map(Number);
      const lons = url.searchParams.get("longitude")!.split(",").map(Number);
      const body = lats.map((lat, i) => {
        const nodeLat = Math.round((lat - declaredShift) / step) * step;
        const nodeLon = Math.round((lons[i] - declaredShift) / step) * step;
        return {
          latitude: nodeLat + declaredShift,
          longitude: nodeLon + declaredShift,
          hourly: { time: ["2026-07-01T00:00"], wave_height: [nodeCode(nodeLat, nodeLon)] },
        };
      });
      return answer(body.length > 1 ? body : body[0]);
    });
    return asked;
  }

  // Point, nearest node: south of Ushant, the Needles, Marseille.
  const CASES = [
    { lat: 48.43, lon: -5.1, node: nodeCode(48 + 5 / 12, -5 - 1 / 12) },
    { lat: 50.66, lon: -1.62, node: nodeCode(50 + 8 / 12, -1 - 7 / 12) },
    { lat: 43.21, lon: 5.3, node: nodeCode(43 + 3 / 12, 5 + 4 / 12) },
  ];

  beforeEach(() => {
    clearMarineCache();
    clearMarcCoverageCache();
    vi.stubGlobal("localStorage", { getItem: () => null, setItem: () => {}, removeItem: () => {} });
  });
  afterEach(() => vi.unstubAllGlobals());

  it.each([["today", HALF_CELL], ["once Open-Meteo has corrected it", 0]])(
    "is the nearest one, %s, on a spot and along a route",
    async (_, declared) => {
      stubMarine(declared);
      for (const { lat, lon, node } of CASES) {
        expect((await fetchMarine(lat, lon))!.wave_height_m[0]).toBe(node);
      }
      clearMarineCache();
      const route = await fetchMarineCorridor(CASES);
      expect(route.map((m) => m!.wave_height_m[0])).toEqual(CASES.map((c) => c.node));
    },
  );

  it("costs no request today, and a single one the day the grid is corrected", async () => {
    let asked = stubMarine(HALF_CELL);
    for (const { lat, lon } of CASES) await fetchMarine(lat, lon);
    expect(asked).toHaveLength(CASES.length);
    clearMarineCache();
    asked = stubMarine(0);
    for (const { lat, lon } of CASES) await fetchMarine(lat, lon);
    expect(asked).toHaveLength(CASES.length + 1);
  });

  it("learns nothing from a quarter-degree cell, the fallback wave model's", async () => {
    const asked = stubMarine(0, 0.25);
    await fetchMarine(48.43, -5.1);
    expect(asked).toHaveLength(1);
  });

  it("keeps the longitude in range near 180°", async () => {
    const asked = stubMarine(HALF_CELL);
    await fetchMarine(-16.88, 179.97);
    expect(Number(new URL(asked[0]).searchParams.get("longitude"))).toBeCloseTo(-179.98833, 4);
  });
});
