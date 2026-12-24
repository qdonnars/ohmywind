// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

/**
 * When the explorer asks again for the forecast it is showing.
 *
 * An app left open, or put away and taken out again, would otherwise show the
 * morning's figures at night. Open-Meteo counts the requests of an address,
 * so a forecast is asked again once it is old enough to have changed, a
 * missing sea sooner, and a refresh that brought nothing is not repeated at
 * every tick.
 */

const MINUTE_MS = 60_000;
/** The age from which a forecast is worth asking again. The fetchers keep
    their answers as long, so a shorter one would get the same figures. */
export const REFRESH_AFTER_MS = 30 * MINUTE_MS;
/** After a refresh that did not bring anything newer. */
const RETRY_AFTER_MS = 5 * MINUTE_MS;
/** While the sea, or the tidal atlases under it, did not answer. */
const SEA_RETRY_AFTER_MS = 2 * MINUTE_MS;

export function isRefreshDue(shown: {
  now: number;
  /** When the forecast on screen was fetched, null with nothing on screen. */
  fetchedAt: number | null;
  /** When the network was last asked for this spot. */
  askedAt: number;
  seaMissing: boolean;
}): boolean {
  const { now, fetchedAt, askedAt, seaMissing } = shown;
  const waited = now - askedAt;
  if (fetchedAt === null) return waited >= RETRY_AFTER_MS;
  if (now - fetchedAt >= REFRESH_AFTER_MS) return waited >= RETRY_AFTER_MS;
  return seaMissing && waited >= SEA_RETRY_AFTER_MS;
}
