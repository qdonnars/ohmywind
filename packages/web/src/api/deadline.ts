// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

/**
 * How long each request may stay without an answer.
 *
 * At sea a phone often shows bars and carries nothing: a request then never
 * fails, it hangs, and so did the screen waiting on it. The limits are wide
 * on purpose. A thin link that does carry something must have time to finish
 * (a spot is four answers of about ten kilobytes); what the reader sees in
 * the meantime does not depend on them (`offline/spotForecast.ts` shows the
 * forecast kept on the device after a few seconds).
 */

/** Wind, sea and tide of one spot. */
export const SPOT_TIMEOUT_MS = 20_000;
/** The same for the points of a route, a hundred kilobytes in one answer. */
export const CORRIDOR_TIMEOUT_MS = 30_000;
/** Our own server, for a computation. It goes to sleep when nobody has used it
    for two days and takes a minute or two to wake up: the limit has to
    outlast that, and the relay in front of it, which answers « unavailable,
    try again in N s » by itself when the wait is too long. */
export const SERVER_TIMEOUT_MS = 120_000;
/** Its tidal atlases along a route: the first call that wakes it up, on the
    way to the computation. Without them the plan would fall back to a much
    coarser current. */
export const ATLAS_CORRIDOR_TIMEOUT_MS = 60_000;

/**
 * Run `task` with a signal that aborts after `ms`, or with `outer`. Ends on a
 * `TimeoutError` in the first case: a failure to say, where an abort asked
 * for by the page (`AbortError`) is not one.
 */
export async function withDeadline<T>(
  ms: number,
  outer: AbortSignal,
  task: (signal: AbortSignal) => Promise<T>,
): Promise<T> {
  const controller = new AbortController();
  const relay = () => controller.abort(outer.reason);
  if (outer.aborted) relay();
  outer.addEventListener("abort", relay, { once: true });
  const timer = setTimeout(
    () => controller.abort(new DOMException("no answer in time", "TimeoutError")),
    ms,
  );
  try {
    return await task(controller.signal);
  } finally {
    clearTimeout(timer);
    outer.removeEventListener("abort", relay);
  }
}
