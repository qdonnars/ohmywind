// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { showSettings } from "../settings/settingsStore";
import type { SettingsViewId } from "../settings/registry";

/**
 * Opens the settings, always on their root view. The one way in, for every
 * control that offers them (the gear of the header, the drawer's entry, a
 * floating button), and callable outside React.
 *
 * Safe to call from a handler that closes another layer in the same breath
 * (the drawer closes, then the settings open): the history entry the
 * settings take waits for the drawer's own to be popped, see `BackStack.open`
 * in `hooks/useBackDismiss.ts`.
 */
export function openSettings(): void {
  showSettings();
}

/**
 * Opens the settings on one of their views, over the root so its « ‹ »
 * leads back there: the plan's boat row opens them on « Bateau ». A function
 * of its own rather than a parameter of `openSettings`, which controls hand
 * straight to `onClick` and would receive the click event.
 */
export function openSettingsOn(view: SettingsViewId): void {
  showSettings(view);
}
