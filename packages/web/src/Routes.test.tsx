// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { act, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useEffect } from "react";

// The pages pull Leaflet, MapLibre and the network: stood in for by a mark
// that counts its mounts, which is all the routing has to answer for.
const mounts = vi.hoisted(() => ({ explore: 0, plan: 0 }));
vi.mock("./App", () => ({
  default: function Explore() {
    useEffect(() => {
      mounts.explore += 1;
    }, []);
    return <p>explorer</p>;
  },
}));
vi.mock("./routes/PlanPage", () => ({
  PlanPage: function Plan() {
    useEffect(() => {
      mounts.plan += 1;
    }, []);
    return <p>plan</p>;
  },
}));
vi.mock("./routes/ComparePage", () => ({ ComparePage: () => <p>comparer</p> }));
vi.mock("./routes/PressPage", () => ({ PressPage: () => <p>presse</p> }));
// The router pings the service worker on every navigation (same seam as
// `router.test.tsx`).
vi.mock("./sw", () => ({
  checkForAppUpdate: vi.fn(),
  flushPendingUpdate: vi.fn(),
}));

import { Routes } from "./Routes";
import { goTo } from "./router";
import { navigate } from "./navigation";
import { isSettingsOpen, hideSettings } from "./settings/settingsStore";

beforeEach(() => {
  mounts.explore = 0;
  mounts.plan = 0;
});

afterEach(async () => {
  act(() => hideSettings());
  await act(async () => {
    await new Promise((r) => setTimeout(r, 20));
  });
  window.history.replaceState(null, "", "/");
});

describe("/config", () => {
  it("opens the explorer with the settings over it, at the explorer's address", () => {
    window.history.replaceState(null, "", "/config");
    render(<Routes />);
    expect(screen.getByText("explorer")).toBeTruthy();
    expect(isSettingsOpen()).toBe(true);
    // Rewritten in place, not stacked: back from there leaves the app, as
    // from any page opened directly.
    expect(window.location.pathname).toBe("/");
    // And the rewrite did not remount the page the settings were opened on.
    expect(mounts.explore).toBe(1);
  });

  it("leaves the settings closed on the explorer itself", () => {
    window.history.replaceState(null, "", "/");
    render(<Routes />);
    expect(screen.getByText("explorer")).toBeTruthy();
    expect(isSettingsOpen()).toBe(false);
  });
});

describe("a plan link received by the installed app", () => {
  it("is read even when a plan is already on screen", () => {
    window.history.replaceState(null, "", "/plan?wpts=48,-4;48.1,-4.1");
    render(<Routes />);
    expect(mounts.plan).toBe(1);
    // The page rewriting its own address stays the page it is.
    act(() => navigate("/plan?wpts=48.00000,-4.00000;48.10000,-4.10000", { replace: true }));
    expect(mounts.plan).toBe(1);
    // The shell hands the link over (`followAppLinks`): each page reads its
    // address once, at mount, so it has to mount again.
    act(() => goTo("/plan?wpts=47,-3;47.1,-3.1&compare=slots", { replace: true }));
    expect(mounts.plan).toBe(2);
    // The launcher shortcut names no plan: the one on screen stays.
    act(() => goTo("/plan", { replace: true }));
    expect(mounts.plan).toBe(2);
  });
});
