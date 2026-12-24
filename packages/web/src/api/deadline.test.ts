// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { withDeadline } from "./deadline";
import { clearWindCorridorCache, fetchAllModels, fetchWindCorridor } from "./openmeteo";
import { clearMarcCoverageCache, clearMarineCache, fetchMarine, fetchMarineCorridor, resetMarcBatchSupport } from "./marine";

/** A network that carries nothing: only a signal ends a request. */
const silent = (_url: unknown, init?: RequestInit) =>
  new Promise<Response>((_, reject) => {
    const signal = init?.signal;
    const end = () => reject(signal!.reason);
    if (signal?.aborted) end();
    signal?.addEventListener("abort", end);
  });

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("withDeadline", () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });

  it("ends a request nobody answers on a timeout, not on an abort", async () => {
    const run = withDeadline(1000, new AbortController().signal, (signal) => silent("", { signal }));
    const seen = expect(run).rejects.toMatchObject({ name: "TimeoutError" });
    await vi.advanceTimersByTimeAsync(1000);
    await seen;
  });

  it("follows the page's own abort, and leaves no timer behind", async () => {
    const page = new AbortController();
    const run = withDeadline(1000, page.signal, (signal) => silent("", { signal }));
    const seen = expect(run).rejects.toMatchObject({ name: "AbortError" });
    page.abort();
    await seen;
    expect(vi.getTimerCount()).toBe(0);
  });
});

// Every timer is run out at once: what matters is that there is one.
describe("a silent network", () => {
  beforeEach(() => {
    clearWindCorridorCache();
    clearMarineCache();
    clearMarcCoverageCache();
    resetMarcBatchSupport();
    vi.stubGlobal("fetch", vi.fn(silent));
    vi.spyOn(AbortSignal, "timeout").mockImplementation(() =>
      AbortSignal.abort(new DOMException("", "TimeoutError")),
    );
  });

  it("leaves nothing hanging on a spot", async () => {
    expect(await fetchAllModels(48.11, -4.61)).toMatchObject({ models: [], failed: true });
    expect(await fetchMarine(48.11, -4.61)).toBeNull();
  });

  it("nor along a route", async () => {
    const coords = [{ lat: 48.12, lon: -4.62 }];
    expect(await fetchWindCorridor(coords, ["AROME"])).toEqual([[]]);
    expect(await fetchMarineCorridor(coords)).toEqual([null]);
  });
});
