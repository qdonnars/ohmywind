// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, cleanup, render, screen } from "@testing-library/react";
import { nowParisHourPrefix, utcMsToParisIso } from "./domain/datetime";
import type { ModelForecast } from "./types";
import type { SpotForecast } from "./offline/spotForecast";
import { saveLastSpot } from "./config/lastSpot";
import App from "./App";

// The map and what floats over it are not the subject, and need a browser.
vi.mock("./components/SpotMap", () => ({ SpotMap: () => null }));
vi.mock("./components/MapTopBar", () => ({ MapTopBar: () => null }));
vi.mock("./components/Onboarding", () => ({ Onboarding: () => null }));
vi.mock("./api/land", () => ({
  fetchIsLand: () => Promise.resolve(false),
  withoutSea: (marine: unknown) => marine,
}));
const load = vi.fn();
vi.mock("./offline/spotForecast", () => ({
  loadSpotForecast: (...args: unknown[]) => load(...args),
}));

const T0 = Date.parse("2026-09-10T08:10:00Z");
const HOUR = 3_600_000;

function forecast(fetchedAt: number, over: Partial<SpotForecast> = {}): SpotForecast {
  const from = Date.parse("2026-09-09T22:00:00Z");
  const time = Array.from({ length: 48 }, (_, i) => utcMsToParisIso(from + i * HOUR));
  const model: ModelForecast = {
    modelName: "AROME",
    hourly: {
      time,
      wind_speed_10m: time.map(() => 12),
      wind_direction_10m: time.map(() => 270),
      wind_gusts_10m: time.map(() => 18),
      weather_code: time.map(() => 1),
    },
  };
  return { models: [model], marine: null, fetchedAt, cachedAt: null, seaCachedAt: null, sea: "ready", failed: false, ...over };
}

const nowColumn = (container: HTMLElement) =>
  container.querySelector('th[aria-current="time"] .sr-only')?.textContent?.trim();

/** The app put away at T0 and taken out again `later` ms after. */
async function comeBack(later: number) {
  vi.setSystemTime(T0 + later);
  await act(async () => {
    document.dispatchEvent(new Event("visibilitychange"));
  });
}

describe("the explorer left open", () => {
  beforeEach(() => {
    localStorage.clear();
    vi.useFakeTimers({ now: T0 });
    saveLastSpot({ name: "Penmarc'h", latitude: 47.8, longitude: -4.38 });
    load.mockReset();
    load.mockImplementation(() => Promise.resolve(forecast(Date.now())));
  });
  afterEach(() => {
    cleanup();
    vi.useRealTimers();
  });

  it("says when its forecast was fetched", async () => {
    await act(async () => void render(<App />));
    expect(screen.getByText(/Prévisions du .*10 sept/)).toBeTruthy();
  });

  it("asks for a new forecast when it comes back hours later, and « Maint. » is the hour it is", async () => {
    const { container } = render(<App />);
    await act(async () => {});
    const before = nowColumn(container);
    await comeBack(3 * HOUR);
    expect(load).toHaveBeenCalledTimes(2);
    expect(nowColumn(container)).not.toBe(before);
    expect(nowParisHourPrefix()).toBe("2026-09-10T13");
    expect(nowColumn(container)).toContain(new Date(T0 + 3 * HOUR).getHours().toString());
  });

  it("shows a kept forecast under its date, with a button that asks again", async () => {
    load.mockImplementation(() => Promise.resolve(forecast(T0 - 5 * HOUR, { cachedAt: T0 - 5 * HOUR })));
    await act(async () => void render(<App />));
    let answer: (f: SpotForecast) => void = () => {};
    load.mockImplementation(() => new Promise((resolve) => (answer = resolve)));
    const asked = load.mock.calls.length;
    const retry = () => screen.getByRole<HTMLButtonElement>("button", { name: "Réessayer" });
    await act(async () => retry().click());
    expect(load).toHaveBeenCalledTimes(asked + 1);
    // The press is seen, and not taken twice.
    expect(retry().disabled).toBe(true);
    await act(async () => answer(forecast(T0)));
    expect(screen.queryByRole("button", { name: "Réessayer" })).toBeNull();
    expect(screen.getAllByText(/Prévisions/)).toHaveLength(1);
  });

  it("leaves a recent one alone, and does not hammer a service that is down", async () => {
    render(<App />);
    await act(async () => {});
    await comeBack(10 * 60_000);
    expect(load).toHaveBeenCalledTimes(1);

    load.mockImplementation(() =>
      Promise.resolve(forecast(T0, { cachedAt: T0 })),
    );
    await comeBack(2 * HOUR);
    await comeBack(2 * HOUR + 60_000);
    expect(load).toHaveBeenCalledTimes(2);
    // The old figures are still there, under their date.
    expect(screen.getAllByText(/Prévisions du/)).toHaveLength(1);
    await comeBack(2 * HOUR + 6 * 60_000);
    expect(load).toHaveBeenCalledTimes(3);
  });
});
