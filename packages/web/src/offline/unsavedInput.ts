// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

/**
 * Whether the page on screen holds something typed that is kept nowhere.
 *
 * Read by the service worker's client (`sw.ts`), which otherwise reloads the
 * page for an update as soon as the app goes to the background.
 */
let unsaved = false;

export function setUnsavedInput(value: boolean): void {
  unsaved = value;
}

export function hasUnsavedInput(): boolean {
  return unsaved;
}
