// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { describe, expect, it } from "vitest";
import { utcMsToParisIso } from "../domain/datetime";
import type { MarineHourly } from "../types";
import { announcedAt, loadAnnouncedCurrent, type AnnouncedDeps } from "./announced";

const HOUR = 3_600_000;
const NOW = Date.UTC(2026, 6, 29, 12, 13);
const TODAY = Date.UTC(2026, 6, 28, 22); // midnight in Paris

function marine(start: number, hours: number, kn: number, extra: Partial<MarineHourly> = {}): MarineHourly {
  const time = Array.from({ length: hours }, (_, i) => utcMsToParisIso(start + i * HOUR));
  const none = time.map(() => null);
  return {
    time,
    wave_height_m: none,
    wave_period_s: none,
    wave_direction_deg: none,
    current_speed_kn: time.map((_, i) => kn + i / 100),
    current_direction_to_deg: time.map(() => 350),
    tide_height_m: none,
    ...extra,
  };
}

function deps(over: Partial<AnnouncedDeps> = {}): AnnouncedDeps {
  return {
    fetchSea: async () => marine(TODAY, 48, 3, { current_source: "marc_finis_250m", atlas_version: "abc" }),
    fetchedAt: () => NOW - 60_000,
    fetchAtlas: async () => null,
    store: { load: async () => null },
    ...over,
  };
}
const load = (d: AnnouncedDeps, online = true) => loadAnnouncedCurrent(48, -4.7, { now: NOW, online }, d);

describe("what was announced", () => {
  it("is the column of the table nearest the hour, not a value in between", async () => {
    const current = await load(deps());
    const at = announcedAt(current, Date.UTC(2026, 6, 29, 12, 10))!;
    expect(at.hour.at).toBe(Date.UTC(2026, 6, 29, 12));
    expect(at.hour.speedKn).toBeCloseTo(3.14);
    expect(at.hour).toMatchObject({
      source: "marc_finis_250m", atlasVersion: "abc", origin: "displayed", loadedAt: NOW - 60_000,
    });
    expect(announcedAt(current, Date.UTC(2026, 6, 29, 12, 40))!.hour.at).toBe(Date.UTC(2026, 6, 29, 13));
  });

  it("names the global model when nothing else does", async () => {
    const current = await load(deps({ fetchSea: async () => marine(TODAY, 48, 1) }));
    expect(announcedAt(current, NOW)!.hour.source).toBe("openmeteo_smoc");
  });

  it("computes yesterday again where an atlas can, and says so", async () => {
    const current = await load(deps({
      fetchAtlas: async (_la, _lo, start, end) =>
        marine(start, (end - start) / HOUR, 2, { current_source: "marc_finis_250m" }),
    }));
    expect(announcedAt(current, NOW - 24 * HOUR)!.hour).toMatchObject({ origin: "recomputed", loadedAt: NOW });
    // Today stays what the table shows.
    expect(announcedAt(current, NOW)!.hour.origin).toBe("displayed");
  });

  it("prefers what the device kept of yesterday", async () => {
    const kept = marine(TODAY - 24 * HOUR, 48, 5, { current_source: "marc_finis_250m" });
    const current = await load(deps({
      store: { load: async () => ({ fetchedAt: NOW - 25 * HOUR, marine: kept }) as never },
      fetchAtlas: async (_la, _lo, start, end) => marine(start, (end - start) / HOUR, 2, { current_source: "marc_finis_250m" }),
    }));
    const hour = announcedAt(current, NOW - 24 * HOUR)!.hour;
    expect(hour.origin).toBe("displayed");
    expect(hour.loadedAt).toBe(NOW - 25 * HOUR);
    expect(hour.speedKn).toBeGreaterThan(5);
  });

  it("has nothing to say of yesterday from the global model", async () => {
    const current = await load(deps({ fetchSea: async () => marine(TODAY, 48, 1) }));
    expect(announcedAt(current, NOW - 24 * HOUR)).toBeNull();
    expect(current.withheld).toBe(false);
  });

  it("keeps two sources apart in the series", async () => {
    const current = await load(deps({
      fetchSea: async () => marine(TODAY, 48, 1),
      fetchAtlas: async (_la, _lo, start, end) => marine(start, (end - start) / HOUR, 6, { current_source: "marc_finis_250m" }),
    }));
    const { series } = announcedAt(current, NOW)!;
    expect(Math.max(...series.speedKn.map((v) => v ?? 0))).toBeLessThan(2);
  });

  it("says when the current is withheld", async () => {
    const current = await load(deps({
      fetchSea: async () => marine(TODAY, 48, 3, { current_unknown: { zone: "Étel", reason: "unresolved" } as never }),
    }));
    expect(current).toEqual({ withheld: true, hours: [] });
  });

  it("without a network, reads the device and asks nobody", async () => {
    const asked: string[] = [];
    const current = await load(deps({
      fetchSea: async () => (asked.push("sea"), null),
      fetchAtlas: async () => (asked.push("atlas"), null),
      store: { load: async () => ({ fetchedAt: NOW - HOUR, marine: marine(TODAY, 48, 4) }) as never },
    }), false);
    expect(asked).toEqual([]);
    expect(announcedAt(current, NOW)!.hour.speedKn).toBeGreaterThan(4);
  });
});
