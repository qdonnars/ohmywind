// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { LAST_SIMULATION_KEY } from "../plan/lastSimulation";
import { LEGACY_STORAGE_KEYS, LOCAL_STORAGE_KEYS } from "../storage/keys";
import { migrateLegacyKey } from "../utils/localStorageMigration";
import { loadLastSpot } from "./lastSpot";

const KEY = LOCAL_STORAGE_KEYS.onboarding;

function hasSavedSpots(): boolean {
  const saved: unknown = JSON.parse(localStorage.getItem(LOCAL_STORAGE_KEYS.customSpots) ?? "[]");
  return Array.isArray(saved) && saved.length > 0;
}

/**
 * Whether nothing has been done here yet: no spot saved nor looked at, no
 * passage computed, the welcome never answered. The point the first visit
 * opens on the reader's own position is not a choice, so it does not count.
 *
 * Storage that throws reads as a returning reader: better no welcome than
 * the same one at every visit.
 */
export function isFirstVisit(): boolean {
  try {
    migrateLegacyKey(LEGACY_STORAGE_KEYS.onboarding, KEY);
    if (localStorage.getItem(KEY) !== null || localStorage.getItem(LAST_SIMULATION_KEY) !== null) return false;
    const last = loadLastSpot();
    return !hasSavedSpots() && (last === null || last.located === true);
  } catch {
    return false;
  }
}

export function endFirstVisit(): void {
  try {
    localStorage.setItem(KEY, "done");
  } catch {
    /* storage blocked: the welcome goes for this visit only */
  }
}
