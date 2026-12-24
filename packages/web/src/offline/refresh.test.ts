// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { describe, expect, it } from "vitest";
import { isRefreshDue } from "./refresh";

const MIN = 60_000;
const NOW = 1_000 * MIN;
const due = (fetched: number | null, asked: number, seaMissing = false) =>
  isRefreshDue({
    now: NOW,
    fetchedAt: fetched === null ? null : NOW - fetched * MIN,
    askedAt: NOW - asked * MIN,
    seaMissing,
  });

describe("isRefreshDue", () => {
  it.each([
    ["a forecast of ten minutes", due(10, 10), false],
    ["a forecast of half an hour", due(30, 30), true],
    ["an old one whose refresh failed a minute ago", due(300, 1), false],
    ["the same, five minutes later", due(300, 5), true],
    ["a fresh wind without the sea, at once", due(1, 1, true), false],
    ["the same, two minutes later", due(2, 2, true), true],
    ["an empty panel just asked for", due(null, 1), false],
    ["an empty panel, five minutes later", due(null, 5), true],
  ])("%s", (_label, seen, expected) => {
    expect(seen).toBe(expected);
  });
});
