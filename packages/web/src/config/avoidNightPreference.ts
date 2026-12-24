// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { LOCAL_STORAGE_KEYS } from "../storage/keys";

/**
 * « Éviter la nuit »: whether a departure or an arrival at night is told
 * among the alerts of a plan. Off until the reader turns it on in « Bateau »:
 * plenty sail at night by choice, and to them the line is noise.
 *
 * It changes what is said, never what is computed: the server gives the fact
 * either way (`PassageReport.ends`), so flipping it recomputes nothing. A
 * plan read by `plan/useAvoidNight.ts` may be told otherwise by its link.
 */

const KEY = LOCAL_STORAGE_KEYS.avoidNight;
const DEFAULT = false;

export function loadAvoidNight(storage: Pick<Storage, "getItem"> = localStorage): boolean {
  try {
    const stored = storage.getItem(KEY);
    if (stored === "1") return true;
    if (stored === "0") return false;
    return DEFAULT;
  } catch {
    return DEFAULT;
  }
}

export function saveAvoidNight(enabled: boolean, storage: Pick<Storage, "setItem"> = localStorage): void {
  try {
    storage.setItem(KEY, enabled ? "1" : "0");
  } catch {
    /* storage unavailable: nothing is remembered, the switch stays off */
  }
  for (const listener of listeners) listener();
}

/** « Tout réinitialiser » in « Bateau ». */
export function resetAvoidNight(): void {
  saveAvoidNight(DEFAULT);
}

const listeners = new Set<() => void>();

/** Hears this page's own writes: the settings open over the planner, and the
    plan under them follows at once. Returns the unsubscribe. */
export function subscribeAvoidNight(listener: () => void): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}
