// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { render } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { TimelineHeader } from "./TimelineHeader";

// 48 h on the Paris clock the forecasts are timed in.
const HOURS = Array.from({ length: 48 }, (_, i) =>
  `2026-07-0${1 + Math.floor(i / 24)}T${String(i % 24).padStart(2, "0")}:00`,
);

afterEach(() => {
  vi.unstubAllEnvs();
});

describe("TimelineHeader, away from Paris time", () => {
  it.each([
    // Paris is an hour ahead: the first cell is 23 h, the evening before.
    ["Europe/Lisbon", [1, 24, 23]],
    ["Europe/Paris", [24, 24]],
    ["Europe/Athens", [23, 24, 1]],
  ])("starts each day at the midnight written under it, in %s", (zone, spans) => {
    vi.stubEnv("TZ", zone);
    const { container } = render(
      <table>
        <TimelineHeader
          times={HOURS}
          forecasts={[]}
          selectedHour={null}
          onSelectHour={() => {}}
          nowHour="2026-07-01T00"
          timezoneMode="local"
        />
      </table>,
    );
    const days = [...container.querySelectorAll<HTMLTableCellElement>("[colspan]")].map((th) => th.colSpan);
    expect(days).toEqual(spans);
  });
});
