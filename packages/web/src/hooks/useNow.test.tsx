// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, renderHook } from "@testing-library/react";
import { useNow } from "./useNow";

const T0 = Date.parse("2026-09-10T08:00:20Z");
const minute = (hhmm: string) => Date.parse(`2026-09-10T${hhmm}:00Z`);

describe("useNow", () => {
  beforeEach(() => {
    vi.useFakeTimers({ now: T0 });
  });
  afterEach(() => {
    vi.useRealTimers();
  });

  it("turns with the minutes while the screen stays open", () => {
    const { result } = renderHook(() => useNow());
    expect(result.current).toBe(minute("08:00"));
    act(() => vi.advanceTimersByTime(40_000));
    expect(result.current).toBe(minute("08:01"));
    act(() => vi.advanceTimersByTime(120_000));
    expect(result.current).toBe(minute("08:03"));
  });

  it("is right at once when the app comes back, its timers having slept", () => {
    const { result } = renderHook(() => useNow());
    vi.setSystemTime(Date.parse("2026-09-10T14:30:00Z"));
    act(() => {
      document.dispatchEvent(new Event("visibilitychange"));
    });
    expect(result.current).toBe(minute("14:30"));
  });

  it("leaves no timer behind", () => {
    const { unmount } = renderHook(() => useNow());
    unmount();
    expect(vi.getTimerCount()).toBe(0);
  });
});
