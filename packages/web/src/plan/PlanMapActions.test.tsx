// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

/**
 * The plan's pills over the map on a phone: « Comparer » and its menu,
 * « Nouvel itinéraire » and its « Annuler », and their fold to an icon when
 * the map runs short.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { createRef } from "react";
import { PlanMapActions, PILLS_COMPACT_BELOW_PX } from "./PlanMapActions";
import { PlanProvider } from "./session/PlanProvider";
import type { PlanContextValue } from "./session/planContext";
import { createInitialState, type PlanState } from "./session/reducer";
import type { InitialSession } from "./session/initial";
import type { PlanActions } from "./session/usePlanSession";
import type { ComplexityScore, PassageReport } from "./types";

const MARSEILLE: [number, number] = [43.29, 5.37];
const PORQUEROLLES: [number, number] = [43.0, 6.2];

const passage = (): PassageReport => ({
  archetype: "cruiser_30ft",
  departure_time: "2026-09-10T08:00:00+02:00",
  arrival_time: "2026-09-10T18:00:00+02:00",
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

const session: InitialSession = {
  waypoints: [MARSEILLE, PORQUEROLLES],
  originWaypoints: [MARSEILLE, PORQUEROLLES],
  archetype: "cruiser_30ft",
  departure: "2026-09-10T08:00",
  timeAnchor: "departure",
  mode: "single",
  compareAxis: "slots",
  fromCompareLink: false,
  tracks: [],
  tracksStale: false,
  sweepEarliest: "2026-09-10T08:00",
  sweepLatest: "2026-09-12T08:00",
  sweepIntervalHours: 3,
  passage: passage(),
  complexity: complexity(),
  windows: null,
  metaWarnings: [],
  forecastUpdatedAt: "2026-09-09T06:00:00Z",
  windowsUpdatedAt: null,
  isStale: false,
  actionTaken: true,
  center: null,
  link: null,
  urlError: null,
  mount: { rewriteUrl: false, fetch: null },
  sources: { route: "url", boat: "url", departure: "url" },
};

/** Every action a no-op spy: these tests look at what the pills ask for. */
function stubActions(): PlanActions {
  return new Proxy({} as PlanActions, {
    get(target, key: string) {
      const store = target as unknown as Record<string, unknown>;
      if (!(key in store)) store[key] = vi.fn();
      return store[key];
    },
  });
}

/** The pills in a map box of `height` px, under a bar whose bottom is at
    `barBottom`, the pill's top at `pillTop`. jsdom lays nothing out: the
    boxes are given their rects by hand. */
function mount(
  state: Partial<PlanState> = {},
  { height = 400, barBottom = 70, pillTop = 330 }: { height?: number; barBottom?: number; pillTop?: number } = {},
) {
  const value: PlanContextValue = {
    state: { ...createInitialState(session), ...state },
    actions: stubActions(),
    archetypes: [],
    isLoading: false,
    compute: vi.fn(),
    computeWindows: vi.fn(),
    notify: vi.fn(),
  };
  const bar = document.createElement("div");
  bar.getBoundingClientRect = () => ({ bottom: barBottom }) as DOMRect;
  const barRef = createRef<HTMLElement>() as { current: HTMLElement | null };
  barRef.current = bar;
  vi.spyOn(HTMLElement.prototype, "getBoundingClientRect").mockImplementation(function (this: HTMLElement) {
    if (this.dataset.mapBox !== undefined) return { height, top: 0, bottom: height } as DOMRect;
    return { top: pillTop, bottom: pillTop + 44, left: 12, height: 44 } as DOMRect;
  });
  render(
    <PlanProvider value={value}>
      <div data-map-box="">
        <PlanMapActions topBarRef={barRef} rootRef={createRef<HTMLDivElement>()} />
      </div>
    </PlanProvider>,
  );
  return value;
}

const comparePill = () => screen.getByRole("button", { name: "Comparer ce trajet" });

beforeEach(() => {
  vi.stubGlobal("innerHeight", 844);
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("PlanMapActions", () => {
  it("shows « Comparer » and « Nouvel itinéraire » on a plan computed for this route", () => {
    mount();
    expect(comparePill().textContent).toContain("Comparer");
    expect(screen.getByRole("button", { name: "Nouvel itinéraire" }).textContent).toContain("Nouvel itinéraire");
  });

  it("leaves « Nouvel itinéraire » alone once the route moved, and no « Recalculer » on the map", () => {
    mount({ isStale: true });
    expect(screen.queryByRole("button", { name: "Comparer ce trajet" })).toBeNull();
    expect(screen.queryByRole("button", { name: /Recalculer/ })).toBeNull();
    expect(screen.getByRole("button", { name: "Nouvel itinéraire" })).toBeTruthy();
  });

  it("leaves « Comparer » out before the plan is computed", () => {
    mount({ passage: null, complexity: null });
    expect(screen.queryByRole("button", { name: "Comparer ce trajet" })).toBeNull();
  });

  it("folds to icons when the map visible under the bar is shorter than the threshold, keeping each name", () => {
    mount({}, { height: 70 + PILLS_COMPACT_BELOW_PX - 1, barBottom: 70 });
    const group = document.querySelector("[data-plan-actions]")!;
    expect(group.hasAttribute("data-compact")).toBe(true);
    expect(comparePill().getAttribute("title")).toBe("Comparer ce trajet");
    expect(screen.getByRole("button", { name: "Nouvel itinéraire" }).getAttribute("title")).toBe("Nouvel itinéraire");
  });

  it("keeps the labels from the threshold up", () => {
    mount({}, { height: 70 + PILLS_COMPACT_BELOW_PX, barBottom: 70 });
    expect(document.querySelector("[data-plan-actions]")!.hasAttribute("data-compact")).toBe(false);
  });

  it("counts what the bar hides: a box of 330 px under an iPhone's bar is a strip of map", () => {
    // Status bar and search bar end 115 px down: 215 px of map are left.
    mount({}, { height: 330, barBottom: 115 });
    expect(document.querySelector("[data-plan-actions]")!.hasAttribute("data-compact")).toBe(true);
  });

  it("opens a menu of the two comparisons, over the pill when the map has room", async () => {
    mount({}, { barBottom: 70, pillTop: 330 });
    const pill = comparePill();
    expect(pill.getAttribute("aria-haspopup")).toBe("menu");
    expect(pill.getAttribute("aria-expanded")).toBe("false");
    await userEvent.click(pill);
    expect(pill.getAttribute("aria-expanded")).toBe("true");
    const menu = screen.getByRole("menu");
    const items = within(menu).getAllByRole("menuitem");
    expect(items.map((i) => i.textContent)).toEqual([
      "D'autres départsMême tracé, d'autres heures",
      "Un autre itinéraireMême heure, un autre tracé",
    ]);
    // Over the pill: anchored by its bottom, 2 px above the 44 px target.
    expect(menu.style.bottom).toBe(`${844 - 330 + 2}px`);
    expect(menu.style.top).toBe("");
    // The focus goes to the first entry.
    expect(document.activeElement).toBe(items[0]);
  });

  it("opens the menu under the pill, over the drawer, when the bar leaves no room above", async () => {
    mount({}, { barBottom: 70, pillTop: 150 });
    await userEvent.click(comparePill());
    const menu = screen.getByRole("menu");
    expect(menu.style.top).toBe(`${150 + 44 + 2}px`);
    expect(menu.style.bottom).toBe("");
  });

  it("opens the departures, or the routes with a variant to draw when there is none", async () => {
    const value = mount();
    await userEvent.click(comparePill());
    await userEvent.click(screen.getByRole("menuitem", { name: /D'autres départs/ }));
    expect(value.actions.openCompare).toHaveBeenCalledWith("slots");
    expect(screen.queryByRole("menu")).toBeNull();
    await userEvent.click(comparePill());
    await userEvent.click(screen.getByRole("menuitem", { name: /Un autre itinéraire/ }));
    expect(value.actions.openCompare).toHaveBeenCalledWith("tracks");
    expect(value.actions.startVariant).toHaveBeenCalledTimes(1);
  });

  it("closes on Escape, giving the focus back to the pill, and on a tap outside, which goes nowhere else", async () => {
    const value = mount();
    await userEvent.click(comparePill());
    await userEvent.keyboard("{Escape}");
    expect(screen.queryByRole("menu")).toBeNull();
    expect(document.activeElement).toBe(comparePill());
    await userEvent.click(comparePill());
    const layer = document.querySelector<HTMLElement>(".fixed.inset-0")!;
    await userEvent.click(layer);
    expect(screen.queryByRole("menu")).toBeNull();
    expect(value.actions.openCompare).not.toHaveBeenCalled();
  });

  it("moves between the entries with the arrows", async () => {
    mount();
    await userEvent.click(comparePill());
    const items = screen.getAllByRole("menuitem");
    await userEvent.keyboard("{ArrowDown}");
    expect(document.activeElement).toBe(items[1]);
    await userEvent.keyboard("{ArrowDown}");
    expect(document.activeElement).toBe(items[0]);
  });

  it("clears the plan without asking, then « Annuler » restores it and says so", async () => {
    const value = mount();
    await userEvent.click(screen.getByRole("button", { name: "Nouvel itinéraire" }));
    expect(value.actions.reset).toHaveBeenCalledTimes(1);
    expect(value.notify).toHaveBeenCalledWith("Tracé effacé", expect.any(Function));
    const undo = vi.mocked(value.notify).mock.calls[0][1]!;
    undo();
    expect(value.actions.restorePlan).toHaveBeenCalledWith(value.state);
    expect(value.notify).toHaveBeenLastCalledWith("Tracé rétabli");
  });
});
