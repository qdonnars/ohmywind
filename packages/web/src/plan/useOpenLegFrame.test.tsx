// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

/**
 * The open leg on a phone: the drawer rises to its detail, the map frames
 * it, and both go back at the close, the reader's hand permitting. The
 * drawer and the map are fakes that record what they are asked.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { renderHook, waitFor } from "@testing-library/react";
import { OPEN_LEG_MAX_ZOOM, OPEN_LEG_MIN_MAP_PX, useOpenLegFrame, type LegDrawer, type LegMap } from "./useOpenLegFrame";

const LEG_A: [number, number][] = [[43.2, 5.3], [43.1, 5.6]];
const LEG_B: [number, number][] = [[43.1, 5.6], [43.0, 6.2]];
const ROUTE: [number, number][] = [[43.2, 5.3], [43.1, 5.6], [43.0, 6.2]];

function fakes() {
  let drags = 0;
  let gestures = 0;
  const drawer: LegDrawer & { drag: () => void } = {
    shownVh: vi.fn(() => 38),
    dragCount: () => drags,
    reveal: vi.fn(async () => {}),
    restoreVh: vi.fn(async () => {}),
    drag: () => {
      drags += 1;
    },
  };
  const map: LegMap & { pinch: () => void } = {
    fitPoints: vi.fn(),
    gestureCount: () => gestures,
    pinch: () => {
      gestures += 1;
    },
  };
  const bar = document.createElement("div");
  bar.getBoundingClientRect = () => ({ bottom: 70 }) as DOMRect;
  return { drawer, map, bar };
}

type Props = { active: boolean; legIdx: number | null; legPoints: [number, number][] | null; planKey: unknown };

function mount(f: ReturnType<typeof fakes>, initial: Props) {
  return renderHook((p: Props) =>
    useOpenLegFrame({
      ...p,
      routePoints: ROUTE,
      drawerRef: { current: f.drawer },
      mapRef: { current: f.map },
      topBarRef: { current: f.bar },
    }),
  { initialProps: initial });
}

const PLAN = {};

beforeEach(() => {
  vi.stubGlobal("innerHeight", 844);
  // The open leg, as LegList marks it.
  const top = document.createElement("tr");
  top.setAttribute("data-leg-open", "");
  const bottom = document.createElement("tr");
  bottom.setAttribute("data-leg-detail", "");
  document.body.append(top, bottom);
});

afterEach(() => {
  document.querySelectorAll("[data-leg-open],[data-leg-detail]").forEach((e) => e.remove());
  vi.unstubAllGlobals();
});

describe("useOpenLegFrame", () => {
  it("raises the drawer to the leg's detail, keeping 140 px of map under the bar, then frames the leg", async () => {
    const f = fakes();
    const { rerender } = mount(f, { active: true, legIdx: null, legPoints: null, planKey: PLAN });
    rerender({ active: true, legIdx: 0, legPoints: LEG_A, planKey: PLAN });
    await waitFor(() => expect(f.map.fitPoints).toHaveBeenCalled());
    expect(f.drawer.reveal).toHaveBeenCalledWith(
      document.querySelector("[data-leg-open]"),
      document.querySelector("[data-leg-detail]"),
      844 - 70 - OPEN_LEG_MIN_MAP_PX,
    );
    expect(f.map.fitPoints).toHaveBeenCalledWith(LEG_A, { maxZoom: OPEN_LEG_MAX_ZOOM, animate: true });
  });

  it("puts the drawer back to its height before, then the whole route, at the close", async () => {
    const f = fakes();
    const { rerender } = mount(f, { active: true, legIdx: null, legPoints: null, planKey: PLAN });
    rerender({ active: true, legIdx: 0, legPoints: LEG_A, planKey: PLAN });
    await waitFor(() => expect(f.map.fitPoints).toHaveBeenCalledTimes(1));
    rerender({ active: true, legIdx: null, legPoints: null, planKey: PLAN });
    await waitFor(() => expect(f.map.fitPoints).toHaveBeenCalledTimes(2));
    expect(f.drawer.restoreVh).toHaveBeenCalledWith(38);
    expect(f.map.fitPoints).toHaveBeenLastCalledWith(ROUTE, { animate: true });
  });

  it("frames the next leg opened, without putting the drawer back", async () => {
    const f = fakes();
    const { rerender } = mount(f, { active: true, legIdx: null, legPoints: null, planKey: PLAN });
    rerender({ active: true, legIdx: 0, legPoints: LEG_A, planKey: PLAN });
    await waitFor(() => expect(f.map.fitPoints).toHaveBeenCalledTimes(1));
    rerender({ active: true, legIdx: 1, legPoints: LEG_B, planKey: PLAN });
    await waitFor(() => expect(f.map.fitPoints).toHaveBeenCalledTimes(2));
    expect(f.map.fitPoints).toHaveBeenLastCalledWith(LEG_B, { maxZoom: OPEN_LEG_MAX_ZOOM, animate: true });
    expect(f.drawer.reveal).toHaveBeenCalledTimes(2);
    expect(f.drawer.restoreVh).not.toHaveBeenCalled();
  });

  it("moves nothing when a step is picked: only the leg is watched", async () => {
    const f = fakes();
    const { rerender } = mount(f, { active: true, legIdx: null, legPoints: null, planKey: PLAN });
    rerender({ active: true, legIdx: 0, legPoints: LEG_A, planKey: PLAN });
    await waitFor(() => expect(f.map.fitPoints).toHaveBeenCalledTimes(1));
    // A step picked re-renders the page, the same leg open.
    rerender({ active: true, legIdx: 0, legPoints: [...LEG_A], planKey: PLAN });
    await new Promise((r) => setTimeout(r, 40));
    expect(f.map.fitPoints).toHaveBeenCalledTimes(1);
    expect(f.drawer.reveal).toHaveBeenCalledTimes(1);
  });

  it("leaves a drawer pulled by hand where it is, then and at the close", async () => {
    const f = fakes();
    const { rerender } = mount(f, { active: true, legIdx: null, legPoints: null, planKey: PLAN });
    rerender({ active: true, legIdx: 0, legPoints: LEG_A, planKey: PLAN });
    await waitFor(() => expect(f.map.fitPoints).toHaveBeenCalledTimes(1));
    f.drawer.drag();
    rerender({ active: true, legIdx: 1, legPoints: LEG_B, planKey: PLAN });
    await waitFor(() => expect(f.map.fitPoints).toHaveBeenCalledTimes(2));
    expect(f.drawer.reveal).toHaveBeenCalledTimes(1);
    rerender({ active: true, legIdx: null, legPoints: null, planKey: PLAN });
    await waitFor(() => expect(f.map.fitPoints).toHaveBeenCalledTimes(3));
    expect(f.drawer.restoreVh).not.toHaveBeenCalled();
  });

  it("does not frame the route again at the close after the reader moved the map", async () => {
    const f = fakes();
    const { rerender } = mount(f, { active: true, legIdx: null, legPoints: null, planKey: PLAN });
    rerender({ active: true, legIdx: 0, legPoints: LEG_A, planKey: PLAN });
    await waitFor(() => expect(f.map.fitPoints).toHaveBeenCalledTimes(1));
    f.map.pinch();
    rerender({ active: true, legIdx: null, legPoints: null, planKey: PLAN });
    await waitFor(() => expect(f.drawer.restoreVh).toHaveBeenCalledWith(38));
    await new Promise((r) => setTimeout(r, 20));
    expect(f.map.fitPoints).toHaveBeenCalledTimes(1);
  });

  it("puts nothing back when the leg closes because the plan was computed again", async () => {
    const f = fakes();
    const { rerender } = mount(f, { active: true, legIdx: null, legPoints: null, planKey: PLAN });
    rerender({ active: true, legIdx: 0, legPoints: LEG_A, planKey: PLAN });
    await waitFor(() => expect(f.map.fitPoints).toHaveBeenCalledTimes(1));
    rerender({ active: true, legIdx: null, legPoints: null, planKey: {} });
    await new Promise((r) => setTimeout(r, 20));
    expect(f.drawer.restoreVh).not.toHaveBeenCalled();
    expect(f.map.fitPoints).toHaveBeenCalledTimes(1);
  });

  it("does nothing from lg up, nor on a plan gone stale", async () => {
    const f = fakes();
    const { rerender } = mount(f, { active: false, legIdx: null, legPoints: null, planKey: PLAN });
    rerender({ active: false, legIdx: 0, legPoints: LEG_A, planKey: PLAN });
    rerender({ active: false, legIdx: null, legPoints: null, planKey: PLAN });
    await new Promise((r) => setTimeout(r, 40));
    expect(f.drawer.reveal).not.toHaveBeenCalled();
    expect(f.drawer.restoreVh).not.toHaveBeenCalled();
    expect(f.map.fitPoints).not.toHaveBeenCalled();
  });

  it("frames at once under reduced motion", async () => {
    vi.stubGlobal("matchMedia", (q: string) => ({
      matches: q.includes("reduce"),
      addEventListener: () => {},
      removeEventListener: () => {},
    }));
    const f = fakes();
    const { rerender } = mount(f, { active: true, legIdx: null, legPoints: null, planKey: PLAN });
    rerender({ active: true, legIdx: 0, legPoints: LEG_A, planKey: PLAN });
    await waitFor(() => expect(f.map.fitPoints).toHaveBeenCalledWith(LEG_A, { maxZoom: OPEN_LEG_MAX_ZOOM, animate: false }));
  });
});
