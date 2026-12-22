// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { useSyncExternalStore } from "react";
import { loadAvoidNight, subscribeAvoidNight } from "./avoidNightPreference";

const read = () => loadAvoidNight();

/** The reader's « Éviter la nuit », as a subscription. */
export function useAvoidNightPreference(): boolean {
  return useSyncExternalStore(subscribeAvoidNight, read, read);
}
