// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

/**
 * Integration: the hook wired to a fake backend, in jsdom.
 *
 * The reducer is covered on its own in `reducer.test.ts`. What this file
 * exercises is the seam between the two: that a computation really is minted
 * with an id, that its reply reaches the reducer, that persistence actually
 * lands in `localStorage` and in the address bar, and that a superseded reply
 * is dropped by the machinery, not just by the reducer in isolation.
 */
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { act, renderHook, waitFor } from "@testing-library/react";
import { isLayerEntry, useBackDismiss } from "../../hooks/useBackDismiss";
import type { PassageReport, ComplexityScore, PassageWindow } from "../types";
import type { InitialSession } from "./initial";
import { toTzAware } from "../../domain/datetime";
import {
  currentConfigFingerprint,
  resolveEfficiency,
  resolveOverrides,
  usePlanSession,
} from "./usePlanSession";
import {
  BASE_POLARS,
  defaultPolarConfig,
  effectivePolar,
  savePolarConfig,
  type PolarConfig,
} from "../../config/polarConfig";
import { ApiError } from "../../api/passage";
import { dismissOfflineNotice, offlineNoticeShown } from "../../offline/offlineNotice";

const fetchPassage = vi.fn();
const fetchPassageWindows = vi.fn();
const fetchPassageByEta = vi.fn();

// The transport is faked; the rest of the module (ApiError, coldStartDelay)
// is the real thing, so the retry path below runs on the real triage.
vi.mock("../../api/passage", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../../api/passage")>();
  return {
    ...actual,
    fetchPassage: (...args: unknown[]) => fetchPassage(...args),
    fetchPassageWindows: (...args: unknown[]) => fetchPassageWindows(...args),
    fetchPassageByEta: (...args: unknown[]) => fetchPassageByEta(...args),
    friendlyError: (raw: string | Error) =>
      `traduit: ${typeof raw === "string" ? raw : raw.message}`,
  };
});

// The route repair runs in a worker of the page; here it leaves the route
// as drawn unless a test gives it a repair.
const prepareRoute = vi.fn();
vi.mock("../repair/client", () => ({
  prepareRoute: (...args: unknown[]) => prepareRoute(...args),
}));

// The corridor sampler talks to Open-Meteo; the plan under test does not care
// what it returns, only that it resolves.
vi.mock("../../api/forecastCache", () => ({
  buildForecastCacheSafe: () => Promise.resolve(undefined),
  singleWindowMs: () => ({ start: 0, end: 0 }),
  sweepWindowMs: () => ({ start: 0, end: 0 }),
  etaWindowMs: () => ({ start: 0, end: 0 }),
}));

const MARSEILLE: [number, number] = [43.29, 5.37];
const PORQUEROLLES: [number, number] = [43.0, 6.2];

/**
 * Naive local times, turned into wire values by `toTzAware`, so the assertions
 * on what lands in the URL hold whatever timezone the runner uses. Hard-coding
 * a Paris offset here read two hours off on a UTC runner.
 */
const RESOLVED_DEPARTURE = "2026-09-10T08:00";
const WINDOW_DEPARTURE = "2026-09-11T06:00";

const passage = (over: Partial<PassageReport> = {}): PassageReport => ({
  archetype: "cruiser_30ft",
  departure_time: toTzAware(RESOLVED_DEPARTURE),
  arrival_time: toTzAware("2026-09-10T18:00"),
  duration_h: 10,
  distance_nm: 55,
  efficiency: 0.75,
  model: "meteofrance_arome_france_hd",
  segments: [],
  warnings: [],
  ...over,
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

const aWindow = (over: Partial<PassageWindow> = {}): PassageWindow => ({
  departure: toTzAware(WINDOW_DEPARTURE),
  arrival: toTzAware("2026-09-11T16:00"),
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
  ...over,
});

const session = (over: Partial<InitialSession> = {}): InitialSession => ({
  waypoints: [MARSEILLE, PORQUEROLLES],
  originWaypoints: over.waypoints ?? [MARSEILLE, PORQUEROLLES],
  archetype: "cruiser_30ft",
  departure: "2026-09-10T08:00",
  timeAnchor: "departure",
  mode: "single",
  compareAxis: "slots",
  sweepEarliest: "2026-09-10T08:00",
  sweepLatest: "2026-09-12T08:00",
  sweepIntervalHours: 3,
  fromCompareLink: false,
  tracks: [],
  tracksStale: false,
  passage: null,
  complexity: null,
  windows: null,
  metaWarnings: [],
  forecastUpdatedAt: null,
  windowsUpdatedAt: null,
  isStale: false,
  actionTaken: true,
  center: null,
  link: null,
  urlError: null,
  mount: { rewriteUrl: false, fetch: null },
  sources: { route: "url", boat: "url", departure: "url" },
  ...over,
});

/** A promise plus the handles to settle it from the test. */
function deferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (reason: unknown) => void;
  const promise = new Promise<T>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}

/** Stable across the re-renders of the composed hook above. */
const sessionWithRoute = { current: session() };

beforeEach(() => {
  sessionWithRoute.current = session();
  fetchPassage.mockReset();
  fetchPassageWindows.mockReset();
  fetchPassageByEta.mockReset();
  prepareRoute.mockReset();
  prepareRoute.mockImplementation((waypoints: [number, number][]) =>
    Promise.resolve({ waypoints }),
  );
  localStorage.clear();
  sessionStorage.clear();
  window.history.replaceState(null, "", "/plan");
});

afterEach(() => {
  vi.restoreAllMocks();
  dismissOfflineNotice();
});

describe("usePlanSession", () => {
  it("computes, shows the result and persists it", async () => {
    fetchPassage.mockResolvedValue({
      passage: passage(),
      complexity: complexity(),
      forecast_updated_at: "2026-09-09T06:00:00Z",
    });
    const { result } = renderHook(() => usePlanSession(session()));

    act(() => result.current.actions.compute());
    expect(result.current.isLoading).toBe(true);

    await waitFor(() => expect(result.current.state.passage).not.toBeNull());
    expect(result.current.isLoading).toBe(false);
    expect(result.current.state.passage?.distance_nm).toBe(55);

    // The address bar and the simulation cache both carry the committed plan.
    expect(window.location.search).toContain("wpts=43.29000,5.37000;43.00000,6.20000");
    const cached = JSON.parse(localStorage.getItem("ow_last_simulation_v1")!);
    expect(cached.single.passage.distance_nm).toBe(55);
    expect(cached.mode).toBe("single");
  });

  it("plans the route the browser repaired, and goes back to the one drawn on request", async () => {
    const repaired = {
      waypoints: [
        { lat: 43.293, lon: 5.369 },
        { lat: 43.2, lon: 5.32, by_server: true },
        { lat: 43.0006, lon: 6.1999 },
      ],
      changes: [
        { code: "route.leg_retraced", params: { leg: 1, retraced_nm: "48.9", straight_nm: "40.4" }, message: "" },
      ],
    };
    prepareRoute.mockResolvedValueOnce({
      waypoints: [[43.293, 5.369], [43.2, 5.32], [43.0006, 6.1999]],
      repaired,
    });
    fetchPassage.mockResolvedValue({
      passage: passage(),
      complexity: complexity(),
      forecast_updated_at: "2026-09-09T06:00:00Z",
    });
    const { result } = renderHook(() => usePlanSession(session()));

    act(() => result.current.actions.compute());
    await waitFor(() => expect(result.current.state.routeRepair).not.toBeNull());
    expect(prepareRoute).toHaveBeenCalledWith([MARSEILLE, PORQUEROLLES], true);
    // The server is sent the repaired route, to plan as it is.
    expect(fetchPassage.mock.calls[0][0].waypoints).toHaveLength(3);
    expect(result.current.state.waypoints).toHaveLength(3);
    expect(result.current.state.routeRepair?.original).toEqual([MARSEILLE, PORQUEROLLES]);
    expect(result.current.state.routeRepair?.changes).toEqual(repaired.changes);
    expect(window.location.search).toContain("wpts=43.29300,5.36900;43.20000,5.32000");

    // A change of departure recomputes the repaired route, repair allowed:
    // the browser finds it at sea and leaves it as it is.
    act(() => result.current.actions.setDeparture("2026-09-11T08:00"));
    act(() => result.current.actions.compute());
    await waitFor(() => expect(fetchPassage).toHaveBeenCalledTimes(2));
    expect(prepareRoute.mock.calls[1][1]).toBe(true);
    expect(fetchPassage.mock.calls[1][0].waypoints).toHaveLength(3);
    await waitFor(() => expect(result.current.state.pending).toBeNull());
    expect(result.current.state.routeRepair).not.toBeNull();

    // « Revenir à mon tracé » : the drawn route, and nothing repairs it.
    act(() => result.current.actions.revertRouteRepair());
    await waitFor(() => expect(fetchPassage).toHaveBeenCalledTimes(3));
    expect(prepareRoute).toHaveBeenLastCalledWith([MARSEILLE, PORQUEROLLES], false);
    expect(fetchPassage.mock.calls[2][0].waypoints).toEqual([MARSEILLE, PORQUEROLLES]);
    await waitFor(() => expect(result.current.state.passage).not.toBeNull());
    expect(result.current.state.routeRepair).toBeNull();
    expect(window.location.search).toContain("wpts=43.29000,5.37000;43.00000,6.20000");
  });

  it("hands the request an abort signal and aborts it when a newer one starts", async () => {
    const first = deferred<unknown>();
    const second = deferred<unknown>();
    fetchPassage.mockReturnValueOnce(first.promise).mockReturnValueOnce(second.promise);
    const { result } = renderHook(() => usePlanSession(session()));

    act(() => result.current.actions.compute());
    await waitFor(() => expect(fetchPassage).toHaveBeenCalledTimes(1));
    const firstSignal = fetchPassage.mock.calls[0][0].signal as AbortSignal;
    expect(firstSignal.aborted).toBe(false);

    act(() => result.current.actions.compute());
    await waitFor(() => expect(fetchPassage).toHaveBeenCalledTimes(2));
    expect(firstSignal.aborted).toBe(true);

    // The stale reply lands anyway (a request already sent can still answer).
    await act(async () => {
      first.resolve({
        passage: passage({ distance_nm: 999 }),
        complexity: complexity(),
        forecast_updated_at: "2026-09-09T06:00:00Z",
      });
      await first.promise;
    });
    expect(result.current.state.passage).toBeNull();
    expect(localStorage.getItem("ow_last_simulation_v1")).toBeNull();

    await act(async () => {
      second.resolve({
        passage: passage({ distance_nm: 55 }),
        complexity: complexity(),
        forecast_updated_at: "2026-09-09T06:00:00Z",
      });
      await second.promise;
    });
    await waitFor(() => expect(result.current.state.passage?.distance_nm).toBe(55));
  });

  it("throws away a result whose route the user edited while it flew", async () => {
    const inFlight = deferred<unknown>();
    fetchPassage.mockReturnValue(inFlight.promise);
    const { result } = renderHook(() => usePlanSession(session()));

    act(() => result.current.actions.compute());
    await waitFor(() => expect(fetchPassage).toHaveBeenCalledTimes(1));
    act(() => result.current.actions.moveWaypoint(1, 42.9, 6.4));

    await act(async () => {
      inFlight.resolve({
        passage: passage({ distance_nm: 999 }),
        complexity: complexity(),
        forecast_updated_at: "2026-09-09T06:00:00Z",
      });
      await inFlight.promise;
    });

    expect(result.current.state.passage).toBeNull();
    expect(result.current.state.isStale).toBe(true);
    // The bug this fixes: the old passage used to be written next to the new
    // waypoints and shown as fresh.
    expect(localStorage.getItem("ow_last_simulation_v1")).toBeNull();
    expect(window.location.search).toBe("");
  });

  it("translates a failure into the user-facing sentence", async () => {
    fetchPassage.mockRejectedValue(new Error("rate limit exceeded"));
    const { result } = renderHook(() => usePlanSession(session()));

    act(() => result.current.actions.compute());
    await waitFor(() => expect(result.current.state.apiError).toBe("traduit: rate limit exceeded"));
    expect(result.current.isLoading).toBe(false);
  });

  it("goes back to its button without an error when there is no network, and computes once it is back", async () => {
    const onLine = vi.spyOn(window.navigator, "onLine", "get").mockReturnValue(false);
    fetchPassage.mockRejectedValueOnce(new TypeError("Failed to fetch"));
    const { result } = renderHook(() => usePlanSession(session({ actionTaken: false })));

    act(() => result.current.actions.compute());
    expect(result.current.state.actionTaken).toBe(true);
    await waitFor(() => expect(result.current.isLoading).toBe(false));
    // Not an error of the server: no frame, the step from before the request.
    expect(result.current.state.apiError).toBeNull();
    expect(result.current.state.retry).toBeNull();
    expect(result.current.state.actionTaken).toBe(false);
    expect(offlineNoticeShown()).toBe(true);

    // The network is back: the same button computes, no reload.
    onLine.mockReturnValue(true);
    dismissOfflineNotice();
    fetchPassage.mockResolvedValueOnce({
      passage: passage(),
      complexity: complexity(),
      forecast_updated_at: "2026-09-09T06:00:00Z",
    });
    act(() => result.current.actions.compute());
    await waitFor(() => expect(result.current.state.passage).not.toBeNull());
    expect(result.current.state.apiError).toBeNull();
  });

  it("tries the failed computation again on « Réessayer »", async () => {
    fetchPassage.mockRejectedValueOnce(new Error("boom")).mockResolvedValueOnce({
      passage: passage(),
      complexity: complexity(),
      forecast_updated_at: "2026-09-09T06:00:00Z",
    });
    const { result } = renderHook(() => usePlanSession(session()));

    act(() => result.current.actions.compute());
    await waitFor(() => expect(result.current.state.apiError).toBe("traduit: boom"));
    act(() => result.current.actions.rerun());
    await waitFor(() => expect(result.current.state.passage).not.toBeNull());
    expect(fetchPassage).toHaveBeenCalledTimes(2);
    expect(result.current.state.apiError).toBeNull();
  });

  it("retries by itself while the backend wakes up, then shows the result", async () => {
    fetchPassage
      .mockRejectedValueOnce(
        new ApiError("backend temporarily unavailable, retry in 1s", "upstream_unavailable", 1),
      )
      .mockResolvedValueOnce({
        passage: passage(),
        complexity: complexity(),
        forecast_updated_at: "2026-09-09T06:00:00Z",
      });
    const { result } = renderHook(() => usePlanSession(session()));

    act(() => result.current.actions.compute());
    await waitFor(() => expect(result.current.state.retry).not.toBeNull());
    expect(result.current.state.retry?.attempt).toBe(1);
    expect(result.current.state.retry?.max).toBe(4);
    expect(result.current.state.apiError).toBeNull();
    expect(result.current.isLoading).toBe(false);

    await waitFor(() => expect(result.current.state.passage).not.toBeNull(), { timeout: 4000 });
    expect(fetchPassage).toHaveBeenCalledTimes(2);
    expect(result.current.state.retry).toBeNull();
    expect(result.current.state.apiError).toBeNull();
  });

  it("gives up with the error once the automatic attempts are spent", async () => {
    fetchPassage.mockRejectedValue(new ApiError("backend temporarily unavailable", "upstream_unavailable", 1));
    const { result } = renderHook(() => usePlanSession(session()));

    act(() => result.current.actions.compute());
    await waitFor(() => expect(result.current.state.apiError).not.toBeNull(), { timeout: 9000 });
    expect(fetchPassage).toHaveBeenCalledTimes(5); // the request, then four retries
    expect(result.current.state.retry).toBeNull();
  }, 12000);

  it("gives a silent server the time to wake up, then says it does not answer", async () => {
    // Only the signal ends the request, as on a link that carries nothing.
    fetchPassage.mockImplementation(
      ({ signal }: { signal: AbortSignal }) =>
        new Promise((_, reject) => signal.addEventListener("abort", () => reject(signal.reason))),
    );
    vi.useFakeTimers();
    try {
      const { result } = renderHook(() => usePlanSession(session({ passage: passage(), complexity: complexity() })));
      act(() => result.current.actions.compute());
      await act(() => vi.advanceTimersByTimeAsync(90_000));
      expect(result.current.isLoading).toBe(true);
      await act(() => vi.advanceTimersByTimeAsync(60_000));
      expect(result.current.isLoading).toBe(false);
      expect(result.current.state.apiError).toMatch(/^traduit/);
      // What was on screen is still there.
      expect(result.current.state.passage).not.toBeNull();
    } finally {
      vi.useRealTimers();
    }
  });

  it("asks for an option again by itself while the backend wakes up", async () => {
    fetchPassage
      .mockRejectedValueOnce(new ApiError("backend temporarily unavailable", "upstream_unavailable", 1))
      .mockResolvedValue({
        passage: passage(),
        complexity: complexity(),
        forecast_updated_at: "2026-09-09T06:00:00Z",
      });
    const track = {
      id: "v1", waypoints: [MARSEILLE, PORQUEROLLES] as [number, number][], createdAt: "",
      passage: null, complexity: null, forecastUpdatedAt: null, error: null,
    };
    const { result } = renderHook(() =>
      usePlanSession(session({ mode: "compare", compareAxis: "tracks", tracks: [track] })),
    );
    act(() => result.current.actions.computeTrack("v1"));
    await waitFor(() => expect(fetchPassage).toHaveBeenCalledTimes(1));
    // Still computing, not failed.
    expect(result.current.state.tracks[0].error).toBeNull();
    await waitFor(() => expect(result.current.state.tracks[0].passage).not.toBeNull(), { timeout: 4000 });
    expect(fetchPassage).toHaveBeenCalledTimes(2);
  });

  it("does not retry a failure that waiting will not fix", async () => {
    fetchPassage.mockRejectedValue(new ApiError("rate limit exceeded", "rate_limited", 30));
    const { result } = renderHook(() => usePlanSession(session()));

    act(() => result.current.actions.compute());
    await waitFor(() => expect(result.current.state.apiError).not.toBeNull());
    expect(result.current.state.retry).toBeNull();
    expect(fetchPassage).toHaveBeenCalledTimes(1);
  });

  it("says nothing when the request was aborted", async () => {
    fetchPassage.mockRejectedValue(
      new DOMException("The user aborted a request.", "AbortError"),
    );
    const { result } = renderHook(() => usePlanSession(session()));

    act(() => result.current.actions.compute());
    await waitFor(() => expect(fetchPassage).toHaveBeenCalled());
    // Give the rejection a turn to land.
    await act(async () => {
      await Promise.resolve();
    });
    expect(result.current.state.apiError).toBeNull();
  });

  it("keeps the two spinners apart", async () => {
    const sweep = deferred<unknown>();
    fetchPassageWindows.mockReturnValue(sweep.promise);
    const { result } = renderHook(() => usePlanSession(session({ mode: "compare" })));

    act(() => result.current.actions.computeWindows());
    expect(result.current.isLoadingSweep).toBe(true);
    expect(result.current.isLoadingSingle).toBe(false);
    // The panel is on the compare view, so it does blank for this one.
    expect(result.current.isLoading).toBe(true);

    await act(async () => {
      sweep.resolve({
        windows: [aWindow()],
        meta_warnings: [],
        meta_notices: [],
        forecast_updated_at: "2026-09-09T06:00:00Z",
      });
      await sweep.promise;
    });
    await waitFor(() => expect(result.current.state.windows).toHaveLength(1));
  });

  it("walks the URL to compute to a picked window", async () => {
    fetchPassageWindows.mockResolvedValue({
      windows: [aWindow({ passage: passage(), complexity_full: complexity() })],
      meta_warnings: [],
      meta_notices: [],
      forecast_updated_at: "2026-09-09T06:00:00Z",
    });
    const { result } = renderHook(() => usePlanSession(session({ mode: "compare" })));

    act(() => result.current.actions.computeWindows());
    await waitFor(() => expect(result.current.state.windows).toHaveLength(1));
    // A sweep leaves the address bar alone: its range is not in the URL.
    expect(window.location.search).toBe("");

    act(() => result.current.actions.selectWindow(result.current.state.windows![0]));
    expect(result.current.state.mode).toBe("single");
    expect(result.current.state.passage).not.toBeNull();
    // Zero refetch: the window carried its own detail.
    expect(fetchPassage).not.toHaveBeenCalled();
    expect(window.location.search).toContain(
      `departure=${encodeURIComponent(WINDOW_DEPARTURE)}`,
    );
    // The compare payload survives next to the freshly picked single result.
    const cached = JSON.parse(localStorage.getItem("ow_last_simulation_v1")!);
    expect(cached.compare.windows).toHaveLength(1);
    expect(cached.mode).toBe("single");
  });

  it("compares from the coming hour when the plan has left", async () => {
    fetchPassageWindows.mockReturnValue(new Promise(() => {}));
    vi.spyOn(Date, "now").mockReturnValue(new Date("2026-09-12T10:20").getTime());
    const { result } = renderHook(() =>
      usePlanSession(session({ passage: passage(), complexity: complexity(), windows: [aWindow()] })),
    );
    // Windows all behind us are not an answer: they are computed again.
    act(() => result.current.actions.openCompare("slots"));
    await waitFor(() => expect(fetchPassageWindows).toHaveBeenCalledTimes(1));
    expect(fetchPassageWindows.mock.calls[0][0].earliest).toBe(toTzAware("2026-09-12T11:00"));
    // The plan itself does not move.
    expect(result.current.state.departure).toBe("2026-09-10T08:00");
    expect(result.current.state.passage).not.toBeNull();
  });

  it("falls back to computing when the picked window carries no detail", async () => {
    fetchPassageWindows.mockResolvedValue({
      windows: [aWindow()],
      meta_warnings: [],
      meta_notices: [],
      forecast_updated_at: "2026-09-09T06:00:00Z",
    });
    fetchPassage.mockResolvedValue({
      passage: passage(),
      complexity: complexity(),
      forecast_updated_at: "2026-09-09T06:00:00Z",
    });
    const { result } = renderHook(() => usePlanSession(session({ mode: "compare" })));

    act(() => result.current.actions.computeWindows());
    await waitFor(() => expect(result.current.state.windows).toHaveLength(1));
    act(() => result.current.actions.selectWindow(result.current.state.windows![0]));
    await waitFor(() => expect(fetchPassage).toHaveBeenCalledTimes(1));
    await waitFor(() => expect(result.current.state.passage).not.toBeNull());
  });

  it("mirrors the uncommitted plan in the tab's draft, and clears it once computed", async () => {
    fetchPassage.mockResolvedValue({
      passage: passage(),
      complexity: complexity(),
      forecast_updated_at: "2026-09-09T06:00:00Z",
    });
    const { result } = renderHook(() => usePlanSession(session()));

    act(() => result.current.actions.appendWaypoint(42.9, 6.4));
    await waitFor(() => expect(sessionStorage.getItem("ow_plan_draft_v1")).not.toBeNull());
    expect(JSON.parse(sessionStorage.getItem("ow_plan_draft_v1")!).waypoints).toHaveLength(3);

    act(() => result.current.actions.compute());
    await waitFor(() => expect(sessionStorage.getItem("ow_plan_draft_v1")).toBeNull());
  });

  it("empties everything on reset", async () => {
    fetchPassage.mockResolvedValue({
      passage: passage(),
      complexity: complexity(),
      forecast_updated_at: "2026-09-09T06:00:00Z",
    });
    const { result } = renderHook(() => usePlanSession(session()));

    act(() => result.current.actions.compute());
    await waitFor(() => expect(localStorage.getItem("ow_last_simulation_v1")).not.toBeNull());

    act(() => result.current.actions.reset());
    await waitFor(() => expect(localStorage.getItem("ow_last_simulation_v1")).toBeNull());
    expect(result.current.state.waypoints).toEqual([]);
    expect(window.location.pathname + window.location.search).toBe("/plan");
  });

  it("still rewinds the address bar when a leg was expanded (back-dismiss layer)", async () => {
    fetchPassage.mockResolvedValue({
      passage: passage(),
      complexity: complexity(),
      forecast_updated_at: "2026-09-09T06:00:00Z",
    });
    // Mirrors how PlanPage wires the two: an expanded leg opens a history
    // entry of its own, and closing it pops that entry back off. The address
    // bar has to be rewritten before that pop, or the pop restores the URL
    // the reset just replaced.
    const { result } = renderHook(() => {
      const session = usePlanSession(sessionWithRoute.current);
      useBackDismiss(session.state.selectedLegIdx !== null, () =>
        session.actions.selectLeg(null),
      );
      return session;
    });

    act(() => result.current.actions.compute());
    await waitFor(() => expect(result.current.state.passage).not.toBeNull());
    act(() => result.current.actions.selectLeg(0));
    await waitFor(() => expect(result.current.state.selectedLegIdx).toBe(0));

    act(() => result.current.actions.reset());
    // Let the pop the closing layer asks for actually run: it is queued, so a
    // naive assertion would pass before it lands.
    await act(async () => {
      await new Promise((resolve) => setTimeout(resolve, 50));
    });
    expect(window.location.pathname + window.location.search).toBe("/plan");
  });

  it("aborts what is in flight when the page goes away", async () => {
    const inFlight = deferred<unknown>();
    fetchPassage.mockReturnValue(inFlight.promise);
    const { result, unmount } = renderHook(() => usePlanSession(session()));

    act(() => result.current.actions.compute());
    await waitFor(() => expect(fetchPassage).toHaveBeenCalledTimes(1));
    const signal = fetchPassage.mock.calls[0][0].signal as AbortSignal;

    unmount();
    expect(signal.aborted).toBe(true);
  });
});

/**
 * The comparison as PlanPage wires it: a layer with a history entry of its
 * own, so the Android back button closes it rather than leaving the app.
 * Picking a slot closes that layer and rewrites the URL in the same commit,
 * and restoring the comparison at mount rewrites the URL as the layer opens:
 * the two moments where `history` is written by both sides at once.
 */
describe("the comparison's history entry", () => {
  /** Let the pop a closing layer asks for actually land: jsdom traverses
      its history on a queue of two tasks, then fires `popstate`. */
  const settle = () =>
    act(async () => {
      await new Promise((resolve) => setTimeout(resolve, 50));
    });

  const here = () => window.location.pathname + window.location.search;

  function useSessionWithCompareLayer(initial: InitialSession) {
    const session = usePlanSession(initial);
    useBackDismiss(session.state.mode === "compare", () => session.actions.closeCompare());
    return session;
  }

  const windowWithDetail = () => aWindow({ passage: passage(), complexity_full: complexity() });

  it("is popped when a slot is picked, and the address bar stays on the plan at the next back press", async () => {
    fetchPassageWindows.mockResolvedValue({
      windows: [windowWithDetail()],
      meta_warnings: [],
      meta_notices: [],
      forecast_updated_at: "2026-09-09T06:00:00Z",
    });
    // An entry under the plan's own, for the back press at the end to land on.
    window.history.pushState(null, "", "/plan");
    const initial = session({ mode: "compare" });
    const { result } = renderHook(() => useSessionWithCompareLayer(initial));
    expect(isLayerEntry(window.history.state)).toBe(true);

    act(() => result.current.actions.computeWindows());
    await waitFor(() => expect(result.current.state.windows).toHaveLength(1));

    act(() => result.current.actions.selectWindow(result.current.state.windows![0]));
    await settle();
    expect(result.current.state.mode).toBe("single");
    const planUrl = here();
    expect(planUrl).toContain(`departure=${encodeURIComponent(WINDOW_DEPARTURE)}`);
    // The layer's entry is gone with the layer: the current entry is the
    // plan's own, not a leftover the next back press would spend for nothing.
    expect(window.history.state).toBeNull();

    // Seed: that leftover made the press after the slot a dead one, and the
    // address bar went back to the departure from before the slot while the
    // panel kept showing the slot's plan (QA, 2026-09-18). Nothing is open
    // now, so the press leaves the plan's entry; the page stays, and the
    // address bar has to stay with it.
    window.history.back();
    await settle();
    expect(result.current.state.passage).not.toBeNull();
    expect(here()).toBe(planUrl);
  });

  it("sits above the address bar rewritten at mount when the comparison is restored from the cache", async () => {
    vi.spyOn(Date, "now").mockReturnValue(new Date("2026-09-10T07:00").getTime());
    window.history.pushState(null, "", "/plan");
    const initial = session({
      mode: "compare",
      windows: [windowWithDetail()],
      mount: { rewriteUrl: true, fetch: null },
      sources: { route: "cache", boat: "cache", departure: "cache" },
    });
    const { result } = renderHook(() => useSessionWithCompareLayer(initial));
    // The address says the comparison while it is on screen, and only then.
    const comparison = `&compare=slots&from=${encodeURIComponent(toTzAware("2026-09-10T08:00"))}&to=${encodeURIComponent(toTzAware("2026-09-12T08:00"))}&step=3`;
    expect(here()).toContain("wpts=43.29000,5.37000;43.00000,6.20000");
    expect(here().endsWith(comparison)).toBe(true);
    const planUrl = here().replace(comparison, "");
    // Seed: the rewrite used to run after the layer had pushed its entry, so
    // it landed on that entry and wiped its token: `history.state` was null
    // right after mount, and « ‹ Plan » could not pop the entry.
    expect(isLayerEntry(window.history.state)).toBe(true);

    // The Android back button: the comparison closes, the page stays, the
    // address bar keeps the plan.
    window.history.back();
    await settle();
    expect(result.current.state.mode).toBe("single");
    expect(window.history.state).toBeNull();
    expect(here()).toBe(planUrl);

    // « ‹ Plan » on the comparison reopened: same outcome, from the inside.
    act(() => result.current.actions.openCompare("slots"));
    expect(isLayerEntry(window.history.state)).toBe(true);
    expect(here()).toBe(planUrl + comparison);
    act(() => result.current.actions.closeCompare());
    await settle();
    expect(window.history.state).toBeNull();
    expect(here()).toBe(planUrl);
    expect(fetchPassageWindows).not.toHaveBeenCalled();
  });
});

/**
 * A `/plan` link may carry the engine and the efficiency the plan was
 * computed on (#534). They win over /config for this plan, and only in the
 * request: the saved preferences are never touched.
 */
describe("the settings a link carries", () => {
  const LINK = { motor: { thresholdKn: 4, speedKn: 5.5 }, efficiency: 0.85 };
  const ok = () => ({
    passage: passage(),
    complexity: complexity(),
    forecast_updated_at: "2026-09-09T06:00:00Z",
  });

  /** The reader's own settings: a cruising coefficient, no engine. */
  function saveOwnSettings(over: Partial<PolarConfig> = {}): string {
    savePolarConfig({ ...defaultPolarConfig(), coefficient: 0.6, ...over });
    return localStorage.getItem("ow_polar_config_v1")!;
  }

  it("leaves the request on /config's settings when the link carries none", async () => {
    saveOwnSettings();
    fetchPassage.mockResolvedValue(ok());
    const { result } = renderHook(() => usePlanSession(session()));
    act(() => result.current.actions.compute());
    await waitFor(() => expect(result.current.state.passage).not.toBeNull());
    const body = fetchPassage.mock.calls[0][0];
    expect(body.efficiency).toBe(0.6);
    expect(body.overrides.polar).toBeUndefined();
    expect(window.location.search).not.toMatch(/motor=|eff=/);
  });

  it("wins over /config, writes nothing to it, and stays in the address bar", async () => {
    const saved = saveOwnSettings();
    fetchPassage.mockResolvedValue(ok());
    const { result } = renderHook(() => usePlanSession(session({ link: LINK })));
    act(() => result.current.actions.compute());
    await waitFor(() => expect(result.current.state.passage).not.toBeNull());

    const body = fetchPassage.mock.calls[0][0];
    expect(body.efficiency).toBe(0.85);
    // No perso polar: the bundled polar of the boat travels, with the engine.
    expect(body.overrides.polar.boat_speed_kn).toEqual(BASE_POLARS.cruiser_30ft.boat_speed_kn);
    expect(body.overrides.polar.motor_threshold_kn).toBe(4);
    expect(body.overrides.polar.motor_speed_kn).toBe(5.5);

    expect(localStorage.getItem("ow_polar_config_v1")).toBe(saved);
    expect(window.location.search).toContain("&motor=4,5.5&eff=0.85");
    // The cached plan says what it was computed on, so a plan on the
    // reader's own settings never restores it, nor the other way round.
    const cached = JSON.parse(localStorage.getItem("ow_last_simulation_v1")!);
    expect(cached.configFingerprint).toBe(currentConfigFingerprint(LINK));
    expect(cached.configFingerprint).not.toBe(currentConfigFingerprint());
  });

  it("puts the link's engine on the reader's perso polar, and keeps theirs when the link has none", () => {
    const cfg: PolarConfig = {
      ...defaultPolarConfig(),
      spi: "asymmetric",
      motorThresholdKn: 2,
      motorSpeedKn: 5,
    };
    const withEngine = resolveOverrides(LINK, "cruiser_30ft", cfg).polar!;
    expect(withEngine.boat_speed_kn).toEqual(effectivePolar(cfg).boat_speed_kn);
    expect(withEngine.motor_threshold_kn).toBe(4);
    expect(withEngine.motor_speed_kn).toBe(5.5);

    const effOnly = { motor: null, efficiency: 0.9 };
    const own = resolveOverrides(effOnly, "cruiser_30ft", cfg).polar!;
    expect(own.motor_threshold_kn).toBe(2);
    expect(own.motor_speed_kn).toBe(5);
    expect(resolveEfficiency(effOnly, cfg)).toBe(0.9);
    expect(resolveEfficiency(null, cfg)).toBe(cfg.coefficient);
  });

  it("keeps the computed plan when all the link says is the night", () => {
    expect(currentConfigFingerprint({ motor: null, efficiency: null, avoidNight: true })).toBe(currentConfigFingerprint());
    expect(currentConfigFingerprint(LINK)).not.toBe(currentConfigFingerprint());
  });

  it("goes back to the reader's settings: parameters out of the address bar, plan recomputed", async () => {
    const saved = saveOwnSettings();
    fetchPassage.mockResolvedValue(ok());
    const { result } = renderHook(() => usePlanSession(session({ link: LINK })));
    act(() => result.current.actions.compute());
    await waitFor(() => expect(result.current.state.passage).not.toBeNull());

    act(() => result.current.actions.clearLinkSettings());
    expect(result.current.state.link).toBeNull();
    expect(window.location.search).not.toMatch(/motor=|eff=/);
    expect(window.location.search).toContain("wpts=43.29000,5.37000;43.00000,6.20000");

    await waitFor(() => expect(fetchPassage).toHaveBeenCalledTimes(2));
    const body = fetchPassage.mock.calls[1][0];
    expect(body.efficiency).toBe(0.6);
    expect(body.overrides.polar).toBeUndefined();
    await waitFor(() => expect(result.current.state.isStale).toBe(false));
    expect(window.location.search).not.toMatch(/motor=|eff=/);
    expect(localStorage.getItem("ow_polar_config_v1")).toBe(saved);
  });

  it("goes with the plan on reset", async () => {
    const { result } = renderHook(() => usePlanSession(session({ link: LINK })));
    act(() => result.current.actions.reset());
    expect(result.current.state.link).toBeNull();
  });
});
