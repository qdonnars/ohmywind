// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { describe, expect, it } from "vitest";
import { notAfterNow, wallNow, wallToUtcMs } from "./clock";

// 29 July 2026, 12:13 UTC: 14:13 in Paris.
const NOW = Date.UTC(2026, 6, 29, 12, 13);

describe("the hour a sailor names", () => {
  it("opens on the last five minutes gone, in the clock of the tables", () => {
    expect(wallNow(NOW, "utc")).toEqual({ day: "today", hour: 12, minute: 10 });
    expect(wallNow(NOW, "boat")).toEqual({ day: "today", hour: 14, minute: 10 });
    expect(wallNow(NOW, "local")).toEqual({ day: "today", hour: new Date(NOW).getHours(), minute: 10 });
  });

  it.each(["local", "utc", "boat"] as const)("goes to UTC and back on the %s clock", (mode) => {
    const at = wallToUtcMs(wallNow(NOW, mode), NOW, mode);
    expect(at).toBe(Date.UTC(2026, 6, 29, 12, 10));
    expect(wallToUtcMs({ ...wallNow(NOW, mode), day: "yesterday" }, NOW, mode)).toBe(at - 24 * 3_600_000);
  });

  it("crosses the first of a month", () => {
    const first = Date.UTC(2026, 7, 1, 9, 0);
    expect(wallToUtcMs({ day: "yesterday", hour: 9, minute: 0 }, first, "utc")).toBe(Date.UTC(2026, 6, 31, 9));
  });

  it("never lets an hour to come through", () => {
    expect(notAfterNow({ day: "today", hour: 18, minute: 0 }, NOW, "utc")).toEqual({ day: "today", hour: 12, minute: 10 });
    expect(notAfterNow({ day: "today", hour: 12, minute: 30 }, NOW, "utc").minute).toBe(10);
    expect(notAfterNow({ day: "today", hour: 9, minute: 55 }, NOW, "utc").minute).toBe(55);
    expect(notAfterNow({ day: "yesterday", hour: 18, minute: 0 }, NOW, "utc").hour).toBe(18);
  });
});
