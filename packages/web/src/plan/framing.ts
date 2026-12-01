// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

/**
 * Whether the camera frames the route when results land.
 *
 * The rule is « only at the user's request » (Calculer, Comparer): a
 * computation the reader did not ask for leaves the camera where they put
 * it. One exception: a route these results retraced at sea. It is not the
 * route the camera framed, it rounds a headland the straight line cut, and on
 * a link opened from elsewhere nobody pressed Calculer.
 *
 * `repair` is the session's repair as the results land, `knownRepair` the one
 * the page held before them: the same object means these results retraced
 * nothing.
 */
export function framesOnResults<Repair extends object>(
  requested: boolean,
  repair: Repair | null,
  knownRepair: Repair | null,
): boolean {
  return requested || (repair !== null && repair !== knownRepair);
}

/** Least height of the frame left for a route between the bar at the top of
    the map and what covers its bottom: on a short map the bottom cover gives
    way before the route shrinks under it. */
const MIN_ROUTE_FRAME_PX = 96;

/**
 * Bottom padding of a route's frame, in px.
 *
 * `basePx` is the padding of a bare map. On a phone the plan's pills
 * (« Comparer », « Nouvel itinéraire ») float over the bottom of the map:
 * `bottomCoverPx` is the height they hide, counted from the bottom edge, and
 * `markerRoomPx` what a waypoint needs under its centre to stay whole above
 * them (its disc and its sounding). The cover is kept clear as far as the map
 * leaves the route a frame of `MIN_ROUTE_FRAME_PX`; on a shorter map the
 * padding gives back what the frame lacks, down to the bare padding.
 */
export function routeBottomPadding(
  mapHeightPx: number,
  topPaddingPx: number,
  basePx: number,
  bottomCoverPx: number,
  markerRoomPx: number,
): number {
  if (bottomCoverPx <= 0) return basePx;
  const clear = bottomCoverPx + markerRoomPx;
  const room = mapHeightPx - topPaddingPx - MIN_ROUTE_FRAME_PX;
  return Math.max(basePx, Math.min(clear, room));
}
