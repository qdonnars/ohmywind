// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { describe, expect, it } from "vitest";
import { framesOnResults, routeBottomPadding } from "./framing";

const repair = () => ({ original: [[48.38, -4.49], [48.64, -2.03]], changes: [] });

describe("framesOnResults", () => {
  it("frames what the reader asked to compute", () => {
    expect(framesOnResults(true, null, null)).toBe(true);
  });

  it("leaves the camera alone on results nobody asked for", () => {
    expect(framesOnResults(false, null, null)).toBe(false);
  });

  it("frames a route the results retraced, a link opened included", () => {
    expect(framesOnResults(false, repair(), null)).toBe(true);
  });

  it("frames a second repair of a route already repaired once", () => {
    expect(framesOnResults(false, repair(), repair())).toBe(true);
  });

  it("does not frame again on results that left the repair as it was", () => {
    const known = repair();
    expect(framesOnResults(false, known, known)).toBe(false);
  });

  it("does not frame when the reader went back to the route as drawn", () => {
    expect(framesOnResults(false, null, repair())).toBe(false);
  });
});

describe("routeBottomPadding", () => {
  it("keeps the bare padding when nothing floats over the bottom of the map", () => {
    expect(routeBottomPadding(460, 150, 40, 0, 40)).toBe(40);
  });

  it("clears the pills, with room for a waypoint and its sounding above them", () => {
    // Pills 64 px high from the bottom edge: the lowest waypoint sits 104 px up.
    expect(routeBottomPadding(460, 150, 40, 64, 40)).toBe(104);
  });

  it("never frames tighter than the bare padding of a tall map", () => {
    expect(routeBottomPadding(1400, 150, 112, 64, 40)).toBe(112);
  });

  it("gives way on a short map, so the route keeps a frame, down to the bare padding", () => {
    // 350 px of map leave exactly the 96 px a route needs.
    expect(routeBottomPadding(350, 150, 40, 64, 40)).toBe(104);
    // 335 px: 15 px short, taken from the bottom.
    expect(routeBottomPadding(335, 150, 40, 64, 40)).toBe(89);
    // A strip of map: the bare padding stands.
    expect(routeBottomPadding(240, 150, 40, 64, 40)).toBe(40);
  });
});
