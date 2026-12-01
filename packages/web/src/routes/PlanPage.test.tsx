// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { afterEach, beforeEach, describe, it, expect, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { ResizableMobileDrawer, type DrawerHandle } from "./PlanPage";
import { createRef } from "react";

/**
 * The mobile drawer's grab handle. jsdom lays nothing out, so what is checked
 * is which of its invisible strips exist: the one reaching down is the one
 * that can sit over the content, and it may only exist over a head.
 */
describe("ResizableMobileDrawer", () => {
  const reach = (side: "above" | "below") =>
    document.querySelector(`[data-handle-reach="${side}"]`);

  it("reaches down over the head of a computed passage, which nothing taps", () => {
    render(
      <ResizableMobileDrawer defaultVh={60} head={<div>14,7 nm · 6h16 · 15:16</div>}>
        <button type="button">Recalculer</button>
      </ResizableMobileDrawer>,
    );
    expect(reach("above")).not.toBeNull();
    expect(reach("below")).not.toBeNull();
  });

  it("does not reach down when the content starts right under the handle", () => {
    // Seed: with the comparison open the drawer has no head, and the strip
    // covered « ‹ Plan » on its first line: measured on a 390 px wide
    // screen, the button spanned 419.75 to 435.75 px and the strip 414 to
    // 430 px, so a tap at its centre landed on the strip (QA, 2026-09-18).
    render(
      <ResizableMobileDrawer defaultVh={60} head={null}>
        <button type="button" aria-label="Revenir au plan">
          Plan
        </button>
      </ResizableMobileDrawer>,
    );
    expect(screen.getByRole("button", { name: "Revenir au plan" })).toBeTruthy();
    expect(reach("above")).not.toBeNull();
    expect(reach("below")).toBeNull();
  });
});

/**
 * The fold to « La route a changé ». jsdom lays nothing out: the drawer's
 * height is read back from its own `height` (in vh of an 844 px screen),
 * its chrome is the 12 px handle, and the banner ends 96 px under the top
 * of the content.
 */
describe("ResizableMobileDrawer, folded to the banner while the route has changed", () => {
  const SCREEN = 844;
  const drawer = () => screen.getByRole("separator").parentElement as HTMLElement;
  const shownVh = () => parseFloat(drawer().style.height);
  const FOLDED_VH = ((12 + 96) / SCREEN) * 100;

  beforeEach(() => {
    localStorage.clear();
    vi.stubGlobal("innerHeight", SCREEN);
    const px = (el: HTMLElement) => (parseFloat(el.style.height) / 100) * SCREEN;
    vi.spyOn(HTMLElement.prototype, "offsetHeight", "get").mockImplementation(function (this: HTMLElement) {
      return this.getAttribute("role") === "separator" ? 12 : this.style.height ? px(this) : 0;
    });
    vi.spyOn(HTMLElement.prototype, "clientHeight", "get").mockImplementation(function (this: HTMLElement) {
      const outer = this.parentElement;
      return outer?.style.height ? px(outer) - 12 : 0;
    });
    vi.spyOn(HTMLElement.prototype, "getBoundingClientRect").mockImplementation(function (this: HTMLElement) {
      return { top: 0, bottom: this.dataset.banner !== undefined ? 96 : 0, left: 0, right: 0, height: 0, width: 0 } as DOMRect;
    });
    HTMLElement.prototype.setPointerCapture = vi.fn();
    HTMLElement.prototype.releasePointerCapture = vi.fn();
  });

  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  const content = (
    <div>
      <div data-banner="">La route a changé</div>
      <div>Départ</div>
    </div>
  );

  it("folds to the banner when the route changes, and goes back to its height after", async () => {
    const { rerender } = render(<ResizableMobileDrawer defaultVh={60} foldTo={null}>{content}</ResizableMobileDrawer>);
    expect(shownVh()).toBe(60);
    rerender(<ResizableMobileDrawer defaultVh={60} foldTo="[data-banner]">{content}</ResizableMobileDrawer>);
    await waitFor(() => expect(shownVh()).toBeCloseTo(FOLDED_VH, 3));
    // Recomputed: the height it had before.
    rerender(<ResizableMobileDrawer defaultVh={60} foldTo={null}>{content}</ResizableMobileDrawer>);
    expect(shownVh()).toBe(60);
  });

  it("stays where the reader pulls it, and folds nothing more in the same episode", async () => {
    const { rerender } = render(<ResizableMobileDrawer defaultVh={60} foldTo="[data-banner]">{content}</ResizableMobileDrawer>);
    await waitFor(() => expect(shownVh()).toBeCloseTo(FOLDED_VH, 3));
    // Pulled up by hand, 300 px.
    const handle = screen.getByRole("separator");
    fireEvent.pointerDown(handle, { clientY: 700, pointerId: 1 });
    fireEvent.pointerMove(handle, { clientY: 400, pointerId: 1 });
    fireEvent.pointerUp(handle, { clientY: 400, pointerId: 1 });
    const pulled = shownVh();
    expect(pulled).toBeGreaterThan(FOLDED_VH + 30);
    // Another point moved: the same episode, the drawer stays.
    rerender(<ResizableMobileDrawer defaultVh={60} foldTo="[data-banner]"><div>{content}</div></ResizableMobileDrawer>);
    await new Promise((r) => setTimeout(r, 50));
    expect(shownVh()).toBe(pulled);
    // Recomputed: left where the reader put it.
    rerender(<ResizableMobileDrawer defaultVh={60} foldTo={null}>{content}</ResizableMobileDrawer>);
    expect(shownVh()).toBe(pulled);
    // A new episode folds again.
    rerender(<ResizableMobileDrawer defaultVh={60} foldTo="[data-banner]">{content}</ResizableMobileDrawer>);
    await waitFor(() => expect(shownVh()).toBeCloseTo(FOLDED_VH, 3));
  });
});

/**
 * The drawer raised to an open leg. Same fake layout as above: the leg's
 * row starts at the top of the content and its detail ends `detailEnd` px
 * under it.
 */
describe("ResizableMobileDrawer, raised to show an open leg", () => {
  const SCREEN = 844;
  const drawer = () => screen.getByRole("separator").parentElement as HTMLElement;
  const shownPx = () => (parseFloat(drawer().style.height) / 100) * SCREEN;
  let detailEnd = 600;

  beforeEach(() => {
    localStorage.clear();
    vi.stubGlobal("innerHeight", SCREEN);
    const px = (el: HTMLElement) => (parseFloat(el.style.height) / 100) * SCREEN;
    vi.spyOn(HTMLElement.prototype, "offsetHeight", "get").mockImplementation(function (this: HTMLElement) {
      return this.getAttribute("role") === "separator" ? 12 : this.style.height ? px(this) : 0;
    });
    vi.spyOn(HTMLElement.prototype, "clientHeight", "get").mockImplementation(function (this: HTMLElement) {
      const outer = this.parentElement;
      return outer?.style.height ? px(outer) - 12 : 0;
    });
    vi.spyOn(HTMLElement.prototype, "getBoundingClientRect").mockImplementation(function (this: HTMLElement) {
      const bottom = this.dataset.legDetail !== undefined ? detailEnd : 0;
      return { top: 0, bottom, left: 0, right: 0, height: 0, width: 0 } as DOMRect;
    });
  });

  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  const content = (
    <div>
      <div data-leg-open="">1 → 2</div>
      <div data-leg-detail="">Pas du tronçon</div>
    </div>
  );

  it("rises to the whole detail when there is room, never lowers, and goes back to the height before", async () => {
    detailEnd = 500;
    const ref = createRef<DrawerHandle>();
    render(<ResizableMobileDrawer ref={ref} defaultVh={38} foldTo={null}>{content}</ResizableMobileDrawer>);
    const before = ref.current!.shownVh();
    await ref.current!.reveal(document.querySelector("[data-leg-open]")!, document.querySelector("[data-leg-detail]")!, 634);
    // The handle and the detail, whole.
    expect(shownPx()).toBeCloseTo(12 + 500 + 1, 0);
    await ref.current!.restoreVh(before);
    expect(parseFloat(drawer().style.height)).toBeCloseTo(38, 3);
  });

  it("stops at the bound that keeps the map in view, the detail then scrolling", async () => {
    detailEnd = 900;
    const ref = createRef<DrawerHandle>();
    render(<ResizableMobileDrawer ref={ref} defaultVh={38} foldTo={null}>{content}</ResizableMobileDrawer>);
    await ref.current!.reveal(document.querySelector("[data-leg-open]")!, document.querySelector("[data-leg-detail]")!, 634);
    expect(shownPx()).toBeCloseTo(634, 0);
  });

  it("counts the times the handle is taken", () => {
    const ref = createRef<DrawerHandle>();
    HTMLElement.prototype.setPointerCapture = vi.fn();
    render(<ResizableMobileDrawer ref={ref} defaultVh={38} foldTo={null}>{content}</ResizableMobileDrawer>);
    expect(ref.current!.dragCount()).toBe(0);
    fireEvent.pointerDown(screen.getByRole("separator"), { clientY: 500, pointerId: 1 });
    expect(ref.current!.dragCount()).toBe(1);
  });
});
