// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { beforeEach, describe, expect, it } from "vitest";
import { LEGACY_STORAGE_KEYS, LOCAL_STORAGE_KEYS } from "../storage/keys";
import { endFirstVisit, isFirstVisit } from "./firstVisit";

const GROIX = { name: "Groix", latitude: 47.64, longitude: -3.45 };

describe("isFirstVisit", () => {
  beforeEach(() => localStorage.clear());

  it("lasts until something is done, then never comes back", () => {
    expect(isFirstVisit()).toBe(true);
    endFirstVisit();
    expect(isFirstVisit()).toBe(false);
  });

  it("does not take the reader's own position for a choice", () => {
    localStorage.setItem(LOCAL_STORAGE_KEYS.lastSpot, JSON.stringify({ ...GROIX, located: true }));
    localStorage.setItem(LOCAL_STORAGE_KEYS.customSpots, "[]");
    expect(isFirstVisit()).toBe(true);
  });

  it.each([
    ["a saved spot", LOCAL_STORAGE_KEYS.customSpots, JSON.stringify([GROIX])],
    ["a spot looked at", LOCAL_STORAGE_KEYS.lastSpot, JSON.stringify(GROIX)],
    ["a passage computed", LOCAL_STORAGE_KEYS.lastSimulation, "{}"],
    ["the former hint answered", LEGACY_STORAGE_KEYS.onboarding, "done"],
    ["a list that does not parse", LOCAL_STORAGE_KEYS.customSpots, "{"],
  ])("is over with %s", (_what, key, value) => {
    localStorage.setItem(key, value);
    expect(isFirstVisit()).toBe(false);
  });
});
