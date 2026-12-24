// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { useSyncExternalStore } from "react";

const MINUTE_MS = 60_000;

/** The minute under way, so that every render of the same minute agrees. */
function currentMinute(): number {
  return Math.floor(Date.now() / MINUTE_MS) * MINUTE_MS;
}

const listeners = new Set<() => void>();
let timer: ReturnType<typeof setTimeout> | null = null;

function wake(): void {
  for (const listener of listeners) listener();
}

function schedule(): void {
  timer = setTimeout(() => {
    wake();
    schedule();
  }, MINUTE_MS - (Date.now() % MINUTE_MS));
}

function subscribe(listener: () => void): () => void {
  if (listeners.size === 0) {
    schedule();
    // A phone stops the timers of an app put away: what counts is the moment
    // it comes back on screen.
    document.addEventListener("visibilitychange", wake);
    window.addEventListener("pageshow", wake);
    window.addEventListener("focus", wake);
  }
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
    if (listeners.size > 0) return;
    if (timer !== null) clearTimeout(timer);
    timer = null;
    document.removeEventListener("visibilitychange", wake);
    window.removeEventListener("pageshow", wake);
    window.removeEventListener("focus", wake);
  };
}

/**
 * The clock, to the minute, kept true while a screen stays open and when the
 * app comes back to the foreground. For what a screen says of the present:
 * « Maint. », a departure that has passed, the age of a forecast.
 */
export function useNow(): number {
  return useSyncExternalStore(subscribe, currentMinute, currentMinute);
}
