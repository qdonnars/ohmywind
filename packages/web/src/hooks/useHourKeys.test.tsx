// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { fireEvent, render, screen } from "@testing-library/react";
import { useRef, useState } from "react";
import { describe, expect, it } from "vitest";
import { useHourKeys } from "./useHourKeys";

const TIMES = ["2026-12-24T09:00", "2026-12-24T10:00", "2026-12-24T11:00"];

function Table({ initial }: { initial: string | null }) {
  const [hour, setHour] = useState(initial);
  const ref = useRef<HTMLDivElement>(null);
  const keys = useHourKeys(TIMES, hour, "2026-12-24T10", setHour, ref);
  return (
    <div ref={ref} {...keys}>
      <output>{hour}</output>
    </div>
  );
}

describe("useHourKeys", () => {
  it("walks the hours and stops at both ends", () => {
    render(<Table initial={TIMES[0]} />);
    const table = screen.getByRole("group");
    const press = (key: string) => {
      fireEvent.keyDown(table, { key });
      return screen.getByRole("status").textContent;
    };
    expect(table.tabIndex).toBe(0);
    expect(press("ArrowRight")).toBe(TIMES[1]);
    expect(press("End")).toBe(TIMES[2]);
    expect(press("ArrowRight")).toBe(TIMES[2]);
    expect(press("Home")).toBe(TIMES[0]);
    expect(press("ArrowLeft")).toBe(TIMES[0]);
  });

  it("starts from the present hour when none is picked, and leaves the other keys alone", () => {
    render(<Table initial={null} />);
    const table = screen.getByRole("group");
    // False when a handler called preventDefault.
    expect(fireEvent.keyDown(table, { key: "ArrowDown" })).toBe(true);
    expect(fireEvent.keyDown(table, { key: "ArrowRight" })).toBe(false);
    expect(screen.getByRole("status").textContent).toBe(TIMES[2]);
  });
});
