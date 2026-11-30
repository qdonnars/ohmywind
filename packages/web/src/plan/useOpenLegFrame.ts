// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { useEffect, useRef, type RefObject } from "react";

/** Least height of map kept in view under the bar over it when the drawer
    rises to show an open leg. */
export const OPEN_LEG_MIN_MAP_PX = 140;
/** The closest the camera goes on a leg: a leg of a few cables would
    otherwise fill the screen at the basemap's last zoom. The zoom
    `recenter` lands on. */
export const OPEN_LEG_MAX_ZOOM = 12;

/** What the episode needs of the drawer (`DrawerHandle` in PlanPage). */
export interface LegDrawer {
  shownVh: () => number;
  dragCount: () => number;
  reveal: (top: Element, bottom: Element, maxPx: number) => Promise<void>;
  restoreVh: (vh: number) => Promise<void>;
}

/** What the episode needs of the map (`PlanMapHandle`). */
export interface LegMap {
  fitPoints: (points: [number, number][], options?: { maxZoom?: number; animate?: boolean }) => void;
  gestureCount: () => number;
}

function reducedMotion(): boolean {
  return typeof window !== "undefined" && typeof window.matchMedia === "function"
    ? window.matchMedia("(prefers-reduced-motion: reduce)").matches
    : false;
}

/**
 * A leg opened on a phone: the drawer rises to show its detail whole (the
 * table of the steps, the card, the arrows), as far as it can while keeping
 * `OPEN_LEG_MIN_MAP_PX` of map under the bar, and then the map frames the
 * leg between the bar and the drawer. Another leg opened frames that one.
 * Closed, the drawer goes back to the height it had before and the map to
 * the whole route.
 *
 * The reader's hand wins: a drawer pulled by its handle since the leg
 * opened is moved no more and not put back; a map dragged, wheeled or
 * pinched while the leg is open is not framed on the route again at the
 * close. A step picked in the carousel changes nothing here: only the leg
 * is watched. A plan computed again, or a route edited, ends the episode
 * without putting anything back (the drawer then follows the results, or
 * folds to « La route a changé »).
 *
 * `active` is the phone's plan view with a fresh result; `planKey` the
 * result itself, whose change means the open leg is another plan's.
 */
export function useOpenLegFrame({
  active,
  legIdx,
  legPoints,
  routePoints,
  planKey,
  drawerRef,
  mapRef,
  topBarRef,
}: {
  active: boolean;
  legIdx: number | null;
  legPoints: [number, number][] | null;
  routePoints: [number, number][];
  planKey: unknown;
  drawerRef: RefObject<LegDrawer | null>;
  mapRef: RefObject<LegMap | null>;
  topBarRef: RefObject<HTMLElement | null>;
}): void {
  // The latest points, for the async steps that run after the render that
  // started them.
  const points = useRef({ leg: legPoints, route: routePoints });
  useEffect(() => {
    points.current = { leg: legPoints, route: routePoints };
  });

  const episode = useRef<{ backVh: number; drags: number; gestures: number; planKey: unknown } | null>(null);
  const shownLeg = useRef<number | null>(null);

  useEffect(() => {
    const previous = shownLeg.current;
    shownLeg.current = legIdx;
    if (!active) {
      episode.current = null;
      return;
    }
    if (legIdx === previous) return;
    const drawer = drawerRef.current;
    const map = mapRef.current;
    if (!drawer || !map) return;
    const animate = !reducedMotion();
    let cancelled = false;

    if (legIdx !== null) {
      if (!episode.current || episode.current.planKey !== planKey) {
        episode.current = {
          backVh: drawer.shownVh(),
          drags: drawer.dragCount(),
          gestures: map.gestureCount(),
          planKey,
        };
      }
      const ep = episode.current;
      // One frame later: the open leg is laid out, and has brought itself
      // into view (`LegExpanded`).
      const raf = requestAnimationFrame(() => {
        void (async () => {
          const top = document.querySelector("[data-leg-open]");
          const bottom = document.querySelector("[data-leg-detail]");
          if (top && bottom && drawer.dragCount() === ep.drags) {
            const barBottom = topBarRef.current?.getBoundingClientRect().bottom ?? 0;
            await drawer.reveal(top, bottom, window.innerHeight - barBottom - OPEN_LEG_MIN_MAP_PX);
          }
          if (cancelled || !points.current.leg) return;
          map.fitPoints(points.current.leg, { maxZoom: OPEN_LEG_MAX_ZOOM, animate });
          // The frame is the page's own: only a gesture after it counts.
          ep.gestures = map.gestureCount();
        })();
      });
      return () => {
        cancelled = true;
        cancelAnimationFrame(raf);
      };
    }

    const ep = episode.current;
    episode.current = null;
    if (!ep || ep.planKey !== planKey) return;
    void (async () => {
      if (drawer.dragCount() === ep.drags) await drawer.restoreVh(ep.backVh);
      if (cancelled) return;
      if (map.gestureCount() === ep.gestures) map.fitPoints(points.current.route, { animate });
    })();
    return () => {
      cancelled = true;
    };
    // Keyed on the leg and on whether the view applies: the points and the
    // handles are read when the steps run.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [legIdx, active]);
}
