// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { LegDetailCard } from "./LegDetailCard";
import { aggregateSteps } from "./aggregateLegs";
import type { SegmentReport } from "./types";

function step(current: Partial<SegmentReport>) {
  const segment = {
    start: { lat: 47.58, lon: -2.9 },
    end: { lat: 47.5, lon: -2.95 },
    distance_nm: 5,
    bearing_deg: 200,
    start_time: "2026-12-23T08:00:00+00:00",
    end_time: "2026-12-23T09:00:00+00:00",
    duration_h: 1,
    tws_kn: 12,
    twd_deg: 270,
    twa_deg: 70,
    polar_speed_kn: 6,
    boat_speed_kn: 5,
    hs_m: null,
    wave_derate_factor: 1,
    sog_kn: 5,
    current_direction_to_deg: 200,
    ...current,
  } as SegmentReport;
  return aggregateSteps([segment], [0, 1], 0.75, 45)[0];
}

describe("the current of a step", () => {
  it("names the race met off the middle of the step", () => {
    render(<LegDetailCard spread={null} notes={[]} header={{ title: "08:00" }} view={step({ current_speed_kn: 2.4, current_max_kn: 6 })} />);
    expect(screen.getByText(/2,4 kn.*, jusqu'à 6,0 kn/)).toBeTruthy();
  });

  it("gives one figure when the strongest is about the same", () => {
    render(<LegDetailCard spread={null} notes={[]} header={{ title: "08:00" }} view={step({ current_speed_kn: 2.4, current_max_kn: 2.7 })} />);
    expect(screen.getByText(/2,4 kn/).textContent).not.toMatch(/jusqu/);
  });
});
