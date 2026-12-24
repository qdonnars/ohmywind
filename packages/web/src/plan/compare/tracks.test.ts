// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { describe, it, expect } from "vitest";
import type { ComplexityScore, PassageReport, SegmentReport } from "../types";
import {
  addVariantPoint,
  isVariantComplete,
  midpointAlong,
  planAsTrack,
  routeOverlays,
  shortTrackName,
  startVariant,
  summariseTrack,
  trackAlerts,
  trackColorToken,
  type Track,
} from "./tracks";

const A: [number, number] = [48.28, -4.6];
const B: [number, number] = [48.45, -5.05];
const M: [number, number] = [48.3, -4.9];

const segment = (distance_nm: number, hs_m: number | null, motor_used = false): SegmentReport => ({
  start: { lat: A[0], lon: A[1] },
  end: { lat: B[0], lon: B[1] },
  distance_nm,
  bearing_deg: 300,
  start_time: "2026-09-13T15:00:00+02:00",
  end_time: "2026-09-13T17:00:00+02:00",
  tws_kn: 12,
  twd_deg: 270,
  twa_deg: 45,
  polar_speed_kn: 5,
  boat_speed_kn: 5,
  duration_h: 2,
  hs_m,
  wave_derate_factor: 1,
  motor_used,
});

const passage = (segments: SegmentReport[], duration_h = 5): PassageReport => ({
  archetype: "cruiser_30ft",
  departure_time: "2026-09-13T15:00:00+02:00",
  arrival_time: "2026-09-13T20:00:00+02:00",
  duration_h,
  distance_nm: segments.reduce((s, x) => s + x.distance_nm, 0),
  efficiency: 0.75,
  model: "arome",
  segments,
  warnings: ["a"],
});

const track = (id: string, p: PassageReport | null): Track => ({
  id,
  waypoints: [A, B],
  createdAt: "",
  passage: p,
  complexity: null,
  forecastUpdatedAt: null, error: null,
});

describe("drawing a variant", () => {
  it("starts on the plan's ends and adds points before the arrival", () => {
    expect(startVariant([A, M, B])).toEqual([A, B]);
    expect(startVariant([A])).toEqual([]);
    const v = addVariantPoint([A, B], M[0], M[1]);
    expect(v).toEqual([A, M, B]);
    expect(isVariantComplete([A, B])).toBe(false);
    expect(isVariantComplete(v)).toBe(true);
  });
});

describe("reading the options", () => {
  it("sums the five figures of a track from its passage", () => {
    const s = summariseTrack(passage([segment(10, 1.0, true), segment(30, 2.0)]), null, false);
    expect(s.distanceNm).toBe(40);
    expect(s.hsAvgM).toBeCloseTo(1.75);
    expect(s.hsMaxM).toBe(2);
    expect(s.motorPct).toBe(25);
    expect(s.alerts).toBe(1);
  });

  it("says the score's warnings in full and only counts the engine's", () => {
    const score: ComplexityScore = {
      level: 3,
      label: "Soutenu",
      wind_level: 2,
      wind_label: "Modéré",
      sea_level: 3,
      sea_label: "Formée",
      tws_max_kn: 14,
      hs_max_m: 1.4,
      rationale: "",
      warnings: [
        {
          kind: "sea",
          level: 3,
          message: "Mer formée : Hs 1.1-1.4 m sur 13.8 nm",
          affected_segments: [1],
          code: "complexity.sea.3",
          params: { hs_range: "1.1-1.4", nm: "13.8" },
        },
      ],
    };
    const a = trackAlerts({ ...passage([segment(20, 1.4)]), warnings: ["vent faible : passage très lent"] }, score, false);
    // The server's figures, in the reader's decimals: none invented.
    expect(a.lines).toEqual(["Mer formée : Hs 1,1–1,4 m sur 13,8 nm"]);
    expect(a.others).toEqual(["Vent faible : passage très lent"]);
    expect(a.sea).toBe(true);
    // A wind warning does not paint the sea.
    const wind = { ...score, warnings: [{ ...score.warnings![0], kind: "wind" as const }] };
    expect(trackAlerts(passage([segment(20, 1.4)]), wind, false).sea).toBe(false);
    const none = trackAlerts({ ...passage([segment(20, 1)]), warnings: [] }, null, false);
    expect(none).toEqual({ lines: [], others: [], sea: false });
  });

  it("colours the options by position and finds the middle of a line", () => {
    expect(trackColorToken(0)).toBe("--ow-route-a");
    expect(trackColorToken(5)).toBe("--ow-route-c");
    const [lat, lon] = midpointAlong([A, B]);
    expect(lat).toBeCloseTo((A[0] + B[0]) / 2, 5);
    expect(lon).toBeCloseTo((A[1] + B[1]) / 2, 5);
  });

  it("draws every option as a ghost while drawing, full on the track axis, and the others dashed under an open one", () => {
    const options = [planAsTrack([A, B], passage([segment(20, 1)]), null), track("v1", null)];
    const drawing = routeOverlays({ options, drawing: true, tracksAxis: true, openedInPlan: false, highlightedTrackId: null, openedTrackId: null });
    expect(drawing.every((o) => o.dashed && o.dim)).toBe(true);
    const axis = routeOverlays({ options, drawing: false, tracksAxis: true, openedInPlan: false, highlightedTrackId: "v1", openedTrackId: null });
    expect(axis.map((o) => o.dim)).toEqual([true, false]);
    expect(axis[0].label).toBe("1 · 5h");
    expect(axis[1].label).toBe("2");
    const opened = routeOverlays({ options, drawing: false, tracksAxis: false, openedInPlan: true, highlightedTrackId: null, openedTrackId: "v1" });
    expect(opened.map((o) => o.id)).toEqual(["plan"]);
    expect(routeOverlays({ options, drawing: false, tracksAxis: false, openedInPlan: false, highlightedTrackId: null, openedTrackId: null })).toEqual([]);
  });
});

describe("shortTrackName", () => {
  it("cuts only a name too long for a button", () => {
    expect(shortTrackName("Par le sud")).toBe("Par le sud");
    expect(shortTrackName("Au large de Groix par la pointe des Chats")).toBe("Au large de Groix par l…");
  });
});
