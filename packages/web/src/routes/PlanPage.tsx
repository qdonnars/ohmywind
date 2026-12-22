// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { useState, useEffect, useLayoutEffect, useMemo, useRef, useCallback, useImperativeHandle, type Ref, type RefObject } from "react";
import { isParsedOk, parsePlanUrl } from "../plan/parseUrl";
import { PlanMap, type PlanMapHandle } from "../plan/PlanMap";
import { WindScaleLegend } from "../plan/WindScaleLegend";
import { DRAWER_HANDLE_REACH_PX, UNDO_MS } from "../domain/gestures";
import { PlanSidebar } from "../plan/PlanSidebar";
import { fetchArchetypes } from "../api/passage";
import { MapTopBar } from "../components/MapTopBar";
import { useCustomSpots } from "../hooks/useCustomSpots";
import type { Archetype } from "../plan/types";
import { LOCAL_STORAGE_KEYS } from "../storage/keys";
import { StatBand } from "../plan/PlanStates";
import { ReturnBanner } from "../plan/ReturnBanner";
import { PlanMapActions } from "../plan/PlanMapActions";
import { useOpenLegFrame } from "../plan/useOpenLegFrame";
import { planAsTrack, routeOverlays } from "../plan/compare/tracks";
import { loadPlanDraft } from "../plan/draft";
import { loadLastSimulation, waypointsEqual } from "../plan/lastSimulation";
import { resolveInitialSession, type InitialSession } from "../plan/session/initial";
import { usePlanSession, currentConfigFingerprint } from "../plan/session/usePlanSession";
import { isRouteStale } from "../plan/session/reducer";
import { framesOnResults } from "../plan/framing";
import { PlanProvider } from "../plan/session/PlanProvider";
import { computeLegSegmentRanges, focusedSegmentIndex } from "../plan/aggregateLegs";
import { loadPolarConfig } from "../config/polarConfig";
import { LocateButton } from "../components/LocateButton";
import { useSeamarks } from "../hooks/useSeamarks";
import { useWaypointDepths } from "../hooks/useWaypointDepths";
import { useGeolocation } from "../hooks/useGeolocation";
import { useBackDismiss } from "../hooks/useBackDismiss";
import { useMapView } from "../hooks/useMapView";
import { LG_MEDIA_QUERY, useMediaQuery } from "../hooks/useMediaQuery";
import { parseMapView, mapViewQuery } from "../utils/mapViewParams";
import { useT } from "../i18n";
import { useKeepScreenOn } from "../hooks/useKeepScreenOn";
import { usePointerWording } from "../hooks/usePointerWording";
import { ZOOM_CLEARANCE_BELOW_PX } from "../components/mapControlsLayout";
import { useKeepAwakeApplies } from "../config/useKeepAwakeApplies";
import { useKeepAwakePreference } from "../config/useKeepAwakePreference";

// ── ResizableMobileDrawer ────────────────────────────────────────────────────
// User-resizable bottom drawer: a 4 px grab-handle at the top responds to
// pointer drag (mouse or touch) and adjusts the drawer height in vh. The
// chosen height persists in localStorage so reload feels stable.

const DRAWER_HEIGHT_KEY = LOCAL_STORAGE_KEYS.drawerHeight;
/** How long a note with nothing to undo stays under the search. */
const NOTICE_MS = 2_600;
const DRAWER_MIN_VH = 12;
const DRAWER_MAX_VH = 90;
/** The grab handle as drawn, and how far its target reaches under it. */
const HANDLE_VISIBLE_PX = 12;
const HANDLE_REACH_BELOW_PX = 16;

export interface DrawerHandle {
  /** Scroll the drawer content back to the top — used when the route turns
   *  stale so the banner that heads it is on screen. */
  scrollToTop: () => void;
  /** The drawer's height on screen, in vh: what to go back to later. */
  shownVh: () => number;
  /** How many times the reader has taken the handle so far: compared
   *  before and after, it says whether the drawer was moved by hand. */
  dragCount: () => number;
  /** Raise the drawer, never lower it, until the content from `top` to
   *  `bottom` shows whole, as far as `maxPx` of height allows, then scroll
   *  that content into view. Resolves once the height has settled. */
  reveal: (top: Element, bottom: Element, maxPx: number) => Promise<void>;
  /** Go back to a height taken earlier (`shownVh`). Resolves once settled. */
  restoreVh: (vh: number) => Promise<void>;
}

/** What the system draws over the bottom of the screen and the drawer does
    not already keep clear with its own padding, in px. The drawer pads
    itself with --ow-sheet-inset-bottom: the whole inset on Android, so this
    is 0 there; nothing on an iPhone, where the content runs under the home
    indicator, so this is the height of the indicator's zone. Only the fold
    uses it: a drawer reduced to one banner and its button has nothing to
    run under the indicator, the button has to stay above it. 0 outside the
    apps and in jsdom. */
function unpaddedBottomInsetPx(outer: HTMLElement): number {
  if (typeof document === "undefined") return 0;
  const probe = document.createElement("div");
  probe.style.cssText = "position:absolute;visibility:hidden;height:env(safe-area-inset-bottom, 0px)";
  document.body.appendChild(probe);
  const insetPx = probe.getBoundingClientRect().height;
  probe.remove();
  const paddedPx = parseFloat(getComputedStyle(outer).paddingBottom) || 0;
  return Math.max(0, insetPx - paddedPx);
}

function reducedMotion(): boolean {
  return typeof window !== "undefined" && typeof window.matchMedia === "function"
    ? window.matchMedia("(prefers-reduced-motion: reduce)").matches
    : false;
}

/** Exported for its test only: the page around it needs a map to render. */
export function ResizableMobileDrawer({ defaultVh, targetVh, resultsFitKey, contentFitKey, foldTo = null, head, children, ref }: {
  defaultVh: number;
  /** Optional auto-target height. When this value changes the drawer
   *  animates to it (CSS transition on ``height``). Manual drag still
   *  overrides until the next ``targetVh`` change. Pass ``undefined`` to
   *  fall back to ``defaultVh`` / persisted height with no auto-resize. */
  targetVh?: number;
  /** Fresh-results signal. Whenever this identity changes (and is non-null)
   *  the drawer fits itself to the results: height shrinks so the content
   *  below the ``data-results-anchor`` marker exactly fills it (never grows,
   *  floored at DRAWER_MIN_VH), then the anchor is scrolled to the top. Net
   *  effect: the recap + results open the view, the mode pills + Recalculer
   *  block sits one scroll-up away, and the map gets the freed space. No-op
   *  when the sidebar isn't showing a filled view (no anchor in the DOM). */
  resultsFitKey?: object | null;
  /** Fit the drawer to the whole of its content: the short steps before a
   *  result (the invitation, the « Calculer » row, the drawing controls)
   *  used to sit in a fixed slot with room to spare under them. Same
   *  contract as `resultsFitKey`: a new identity re-fits, null leaves the
   *  height alone. */
  contentFitKey?: object | null;
  /** The route moved since the plan was computed (a phone, single mode):
   *  a selector of the « La route a changé » banner at the top of the
   *  content. When it turns non-null the drawer folds to that banner alone,
   *  measured, above the bottom safe area, so the map takes the rest of the
   *  screen; when it turns null again (recomputed, cleared, put back) the
   *  drawer goes back to the height it had before. Once per episode: a drag
   *  of the handle meanwhile leaves the drawer where the reader puts it,
   *  then and after, and further edits of the route fold nothing. */
  foldTo?: string | null;
  /** Rendered in the drawer chrome, between the grab handle and the
   *  scrolling content, so it never scrolls away: the totals band of a
   *  computed passage. Counted with the handle in the fit-to-results
   *  measure, since both take their height from the drawer, not from the
   *  content below the anchor. */
  head?: React.ReactNode;
  children: React.ReactNode;
  /** Imperative handle, for the page to scroll the drawer back to the top.
   *  A plain prop since React 19: `forwardRef` is no longer needed to
   *  receive one. */
  ref?: Ref<DrawerHandle>;
}) {
  const { t } = useT();
  const [vh, setVh] = useState<number>(() => {
    try {
      const raw = localStorage.getItem(DRAWER_HEIGHT_KEY);
      const parsed = raw ? Number(raw) : NaN;
      return Number.isFinite(parsed) ? Math.max(DRAWER_MIN_VH, Math.min(DRAWER_MAX_VH, parsed)) : defaultVh;
    } catch {
      return defaultVh;
    }
  });
  const dragRef = useRef<{ startY: number; startVh: number } | null>(null);
  const outerRef = useRef<HTMLDivElement>(null);
  const contentRef = useRef<HTMLDivElement>(null);
  // Animate only when the auto-target moves the drawer; user drag should
  // feel direct (no easing lag). Toggled in onPointerDown/onPointerUp.
  const [isAnimating, setIsAnimating] = useState(false);

  function persist(next: number) {
    try { localStorage.setItem(DRAWER_HEIGHT_KEY, String(next)); } catch { /* best-effort */ }
  }

  // React to targetVh changes: clamp to bounds and animate. We deliberately
  // do NOT persist this value — auto-targets follow app state, while
  // localStorage captures the user's deliberate drag preference.
  //
  // Adjusted while rendering rather than from an effect: the target is a
  // function of where the user stands in the flow, so an effect meant
  // painting the previous height first and only then the right one. React
  // re-runs this render before committing anything, so nothing flashes.
  const [appliedTarget, setAppliedTarget] = useState<number | null>(null);
  if (targetVh != null && targetVh !== appliedTarget) {
    setAppliedTarget(targetVh);
    setVh(Math.max(DRAWER_MIN_VH, Math.min(DRAWER_MAX_VH, targetVh)));
    setIsAnimating(true);
  }

  // One timer for every animated height change, wherever it came from: the
  // transition is 280 ms, the flag is dropped a beat later so a user drag
  // starting right after still feels direct.
  useEffect(() => {
    if (!isAnimating) return;
    const t = setTimeout(() => setIsAnimating(false), 320);
    return () => clearTimeout(t);
  }, [isAnimating]);

  // Fit-to-results: see the ``resultsFitKey`` prop doc. Runs one frame after
  // render (rAF) so the filled view is measurable; the height is written to
  // the DOM directly (transition suppressed) so the scroll clamp updates in
  // the same frame — a CSS-animated shrink would keep max-scroll at 0 until
  // the transition ends and the anchor could never reach the top. setVh then
  // re-renders the same height so React state stays the source of truth.
  // Deliberately not persisted: app-driven, like targetVh. Declared after the
  // targetVh effect so on a cache-hydrated mount (both fire) the fit wins.
  useEffect(() => {
    const raf = requestAnimationFrame(() => {
      const outer = outerRef.current;
      const container = contentRef.current;
      if (!outer || !container) return;
      if (resultsFitKey == null) {
        // Back to a form view (mode toggled before its results exist, or
        // reset): restore the flow-driven target height and rewind the
        // scroll — a previous fit may have left the drawer in its compact
        // slot, scrolled past the pills, which would open the form
        // mid-content.
        container.scrollTop = 0;
        if (targetVh != null) {
          setIsAnimating(true);
          setVh(Math.max(DRAWER_MIN_VH, Math.min(DRAWER_MAX_VH, targetVh)));
          setTimeout(() => setIsAnimating(false), 320);
        }
        return;
      }
      const anchor = container.querySelector<HTMLElement>("[data-results-anchor]");
      if (!anchor) return;
      if (outer.offsetHeight === 0) return; // nothing measurable yet
      const anchorTop =
        anchor.getBoundingClientRect().top - container.getBoundingClientRect().top + container.scrollTop;
      // Real content extent, NOT container.scrollHeight — scrollHeight is
      // floored at clientHeight, so when the content is shorter than the
      // drawer it would count the empty space and the fit would stop short.
      const contentEnd = container.lastElementChild?.getBoundingClientRect().bottom
        ?? container.getBoundingClientRect().bottom;
      const belowPx = contentEnd - anchor.getBoundingClientRect().top;
      const chromePx = outer.offsetHeight - container.clientHeight; // grab handle + head + border
      const currentVh = (outer.offsetHeight / window.innerHeight) * 100;
      // −1 px absorbs sub-pixel rounding: the visible slot must stay ≤ the
      // content below the anchor, or the scroll clamp leaves a sliver of the
      // Recalculer bar visible at the top.
      const desiredVh = ((belowPx - 1 + chromePx) / window.innerHeight) * 100;
      const next = Math.max(DRAWER_MIN_VH, Math.min(currentVh, desiredVh));
      setIsAnimating(false);
      outer.style.transition = "none";
      outer.style.height = `${next}vh`;
      container.scrollTop = anchorTop;
      setVh(next);
    });
    return () => cancelAnimationFrame(raf);
  }, [resultsFitKey, targetVh]);

  // Fit-to-content: see the ``contentFitKey`` prop doc. Measured one frame
  // after render like the fit above, from the content's real extent rather
  // than ``scrollHeight``, which is floored at the container's height.
  // Animated: it moves the drawer to a height the reader did not choose,
  // and a jump would read as a glitch. Bounded like every other height.
  useEffect(() => {
    if (contentFitKey == null) return;
    const raf = requestAnimationFrame(() => {
      const outer = outerRef.current;
      const container = contentRef.current;
      if (!outer || !container || outer.offsetHeight === 0) return;
      const top = container.getBoundingClientRect().top;
      const end = container.lastElementChild?.getBoundingClientRect().bottom ?? top;
      const contentPx = end - top + container.scrollTop;
      const chromePx = outer.offsetHeight - container.clientHeight;
      const desiredVh = ((contentPx + chromePx + 1) / window.innerHeight) * 100;
      container.scrollTop = 0;
      setIsAnimating(true);
      setVh(Math.max(DRAWER_MIN_VH, Math.min(DRAWER_MAX_VH, desiredVh)));
    });
    return () => cancelAnimationFrame(raf);
  }, [contentFitKey]);

  // Fold to the banner: see the ``foldTo`` prop doc. The episode holds the
  // height to go back to, and whether the reader has since moved the drawer
  // by hand. Started after the fits above, so a fit keyed by the same edit
  // (the route's options dropped) does not undo the fold.
  const foldRef = useRef<{ backVh: number; manual: boolean } | null>(null);
  useEffect(() => {
    if (foldTo == null || foldRef.current) return;
    const outer = outerRef.current;
    const shownVh = outer && outer.offsetHeight > 0 ? (outer.offsetHeight / window.innerHeight) * 100 : vh;
    foldRef.current = { backVh: Math.min(vh, shownVh), manual: false };
    const raf = requestAnimationFrame(() => {
      const outer = outerRef.current;
      const container = contentRef.current;
      const target = container?.querySelector(foldTo);
      if (!outer || !container || !target || outer.offsetHeight === 0) return;
      container.scrollTop = 0;
      const chromePx = outer.offsetHeight - container.clientHeight;
      const bannerPx = target.getBoundingClientRect().bottom - container.getBoundingClientRect().top;
      // `chromePx` carries the part of the bottom safe area the drawer pads
      // itself with; the rest (an iPhone's home indicator) is added here.
      const px = chromePx + bannerPx + unpaddedBottomInsetPx(outer);
      setIsAnimating(!reducedMotion());
      setVh(Math.max(DRAWER_MIN_VH, Math.min(DRAWER_MAX_VH, (px / window.innerHeight) * 100)));
    });
    return () => cancelAnimationFrame(raf);
    // The fold is taken once, on entering the episode: `vh` is read, not
    // followed.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [foldTo]);
  // Back to the height before the fold, at once and before the fit to the
  // new results measures the drawer (a layout effect, without the height's
  // transition): that fit only ever shrinks it.
  useLayoutEffect(() => {
    if (foldTo != null) return;
    const episode = foldRef.current;
    if (!episode) return;
    foldRef.current = null;
    if (episode.manual) return;
    setIsAnimating(false);
    setVh(episode.backVh);
  }, [foldTo]);

  // Taken by hand: counted, so a caller can tell whether the reader moved
  // the drawer since it last looked (the open leg's episode in PlanPage).
  const dragCountRef = useRef(0);
  // An animated change of height settles with its transition (280 ms); the
  // callers measure the map only then.
  const settle = (animated: boolean) =>
    new Promise<void>((resolve) => {
      if (animated) setTimeout(resolve, 320);
      else requestAnimationFrame(() => resolve());
    });

  useImperativeHandle(ref, () => ({
    scrollToTop: () => {
      contentRef.current?.scrollTo({ top: 0 });
    },
    shownVh: () => {
      const outer = outerRef.current;
      return outer && outer.offsetHeight > 0 ? (outer.offsetHeight / window.innerHeight) * 100 : vh;
    },
    dragCount: () => dragCountRef.current,
    reveal: async (top, bottom, maxPx) => {
      const outer = outerRef.current;
      const container = contentRef.current;
      if (!outer || !container || outer.offsetHeight === 0) return;
      const box = container.getBoundingClientRect();
      const from = top.getBoundingClientRect().top - box.top + container.scrollTop;
      const to = bottom.getBoundingClientRect().bottom - box.top + container.scrollTop;
      const chromePx = outer.offsetHeight - container.clientHeight;
      const ceiling = Math.min(maxPx, (DRAWER_MAX_VH / 100) * window.innerHeight);
      const nextPx = Math.max(outer.offsetHeight, Math.min(ceiling, chromePx + (to - from) + 1));
      const animated = nextPx > outer.offsetHeight + 0.5 && !reducedMotion();
      if (nextPx > outer.offsetHeight + 0.5) {
        setIsAnimating(animated);
        setVh((nextPx / window.innerHeight) * 100);
      }
      await settle(animated);
      // In view: from the top of the leg, or as much of its end as fits.
      const view = container.clientHeight;
      if (to - from <= view) {
        if (from < container.scrollTop) container.scrollTop = from;
        else if (to > container.scrollTop + view) container.scrollTop = to - view;
      } else {
        container.scrollTop = from;
      }
    },
    restoreVh: async (next) => {
      const animated = !reducedMotion();
      setIsAnimating(animated);
      setVh(Math.max(DRAWER_MIN_VH, Math.min(DRAWER_MAX_VH, next)));
      await settle(animated);
    },
  }), [vh]);

  function onPointerDown(e: React.PointerEvent<HTMLDivElement>) {
    e.preventDefault();
    dragCountRef.current += 1;
    // Moved by hand during a fold: it stays where the reader puts it.
    if (foldRef.current) foldRef.current.manual = true;
    (e.currentTarget as HTMLDivElement).setPointerCapture(e.pointerId);
    // From the height on screen, not the one asked for: the column may have
    // shrunk the drawer (see `min-h-0` below), and a drag starting from the
    // larger figure would move nothing for its first centimetres.
    const outer = outerRef.current;
    const shownVh = outer && outer.offsetHeight > 0 ? (outer.offsetHeight / window.innerHeight) * 100 : vh;
    dragRef.current = { startY: e.clientY, startVh: Math.min(vh, shownVh) };
  }
  function onPointerMove(e: React.PointerEvent<HTMLDivElement>) {
    if (!dragRef.current) return;
    const dy = dragRef.current.startY - e.clientY; // up = positive
    const vhDelta = (dy / window.innerHeight) * 100;
    const next = Math.max(DRAWER_MIN_VH, Math.min(DRAWER_MAX_VH, dragRef.current.startVh + vhDelta));
    setVh(next);
  }
  function onPointerUp(e: React.PointerEvent<HTMLDivElement>) {
    if (dragRef.current) {
      persist(vh);
      dragRef.current = null;
    }
    (e.currentTarget as HTMLDivElement).releasePointerCapture?.(e.pointerId);
  }

  // `min-h-0`, not `shrink-0`: the drawer is the one part of the column that
  // gives way when the column overflows. Its height is a share of the
  // viewport while the map above it keeps a least height that grows with the
  // top safe-area inset (the bar floating over it);
  // on an iPhone (62 px of inset) a drawer at 90 vh pushed the column some
  // 35 px past the bottom of the screen. The page clips that, but every
  // scrollIntoView of the panel (an opened leg, the comparison doors) or a
  // focused field could then scroll the whole column to reach the hidden
  // strip, which shifted the page up.
  return (
    <div
      ref={outerRef}
      className="min-h-0 border-t flex flex-col"
      style={{
        height: `${vh}vh`,
        // On Android the drawer ends above what the system draws over the
        // bottom of the screen, three buttons (48 px) or a gesture bar: its
        // own background fills the strip under them, and nothing to read or
        // to press goes there (the feet of the comparisons, « Retenir »,
        // « Terminer et comparer », sat under the buttons of the system).
        // On an iPhone it goes down to the edge of the screen, the content
        // running under the home indicator (--ow-sheet-inset-bottom is 0
        // there, see index.css). Every measure below reads the chrome as
        // `outer.offsetHeight - container.clientHeight`, which counts this
        // padding, so the fits need no term for it.
        paddingBottom: "var(--ow-sheet-inset-bottom)",
        background: "var(--ow-bg-1)",
        borderColor: "var(--ow-line)",
        transition: isAnimating ? "height 280ms cubic-bezier(0.4, 0, 0.2, 1)" : undefined,
      }}
    >
      {/* Grab handle. 12 px on screen, up to 40 px under the finger: the
          strip itself is what the eye sees, and two invisible strips inside
          it extend the target. One reaches DRAWER_HANDLE_REACH_PX up over
          the map: a thumb aiming at the handle lands above it more often
          than below, and above it is the map, where a resting finger used
          to place a waypoint (#389). The other reaches HANDLE_REACH_BELOW_PX
          down over the head of the drawer, the totals band, which nothing
          taps. That strip exists only with a head: without one, the first
          line of the scrolling content sits right under the handle, and the
          strip took the taps meant for it. The « ‹ Plan » of a comparison,
          16 px tall, was under it for all but its last pixels, and the
          content fitted to the results scrolls a few pixels more under the
          chrome (QA of 2026-09-18). The 28 px this shipped with as a
          visible strip took a quarter of the peek for a bar 4 px tall. It
          stays under the 44 px touch guideline on purpose: at DRAWER_MIN_VH
          the drawer is a peek. `chromePx` in the fit-to-results effect
          reads the height from the DOM, so nothing else needs updating.
          Only the content scrolls, so nothing clips the strips; they are
          raised above the Leaflet panes, which are positioned with
          z-indexes of their own. */}
      <div
        role="separator"
        aria-orientation="horizontal"
        aria-label={t("plan.panel.resize")}
        onPointerDown={(e) => { setIsAnimating(false); onPointerDown(e); }}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerUp}
        onPointerCancel={onPointerUp}
        className="relative shrink-0 flex items-center justify-center cursor-row-resize touch-none"
        style={{ height: HANDLE_VISIBLE_PX, background: "var(--ow-bg-1)", zIndex: 1 }}
      >
        <span
          aria-hidden="true"
          data-handle-reach="above"
          className="absolute inset-x-0"
          style={{ top: -DRAWER_HANDLE_REACH_PX, height: DRAWER_HANDLE_REACH_PX, zIndex: 700 }}
        />
        {head != null && (
          <span
            aria-hidden="true"
            data-handle-reach="below"
            className="absolute inset-x-0"
            style={{ bottom: -HANDLE_REACH_BELOW_PX, height: HANDLE_REACH_BELOW_PX, zIndex: 700 }}
          />
        )}
        <span
          className="block rounded-full"
          style={{ width: 36, height: 4, background: "var(--ow-line-2)" }}
        />
      </div>
      {head}
      {/* `relative`: every scroll container is the containing block of its
          absolutely positioned content. Without it, an `sr-only` text in a
          static cell (« , Mer formée ») was placed against the root, below
          the fold, and the whole page scrolled under the status bar
          (QA of 2026-11-24). `tests/scrollContainers.test.ts` keeps the rule. */}
      <div ref={contentRef} className="relative flex-1 min-h-0 overflow-y-auto">{children}</div>
    </div>
  );
}

// ── FloatingDesktopPanel ─────────────────────────────────────────────────────
// Desktop equivalent of ResizableMobileDrawer: from lg up, the planner's
// panel is a card floating over the right of the map, 12 px from the edges
// of the screen, the map running under it (`.ow-plan-panel` in index.css). A
// small bar straddling its left edge adjusts its width in px, persisted in
// localStorage so a reload feels stable. Useful when comparing windows: the
// 7-column table is cramped at 320–384 px.

const SIDEBAR_WIDTH_KEY = LOCAL_STORAGE_KEYS.sidebarWidth;
const SIDEBAR_MIN_PX = 280;
const SIDEBAR_MAX_PX = 800;

function FloatingDesktopPanel({
  defaultPx,
  panelRef,
  children,
}: {
  defaultPx: number;
  /** The panel itself, for the map to frame a route left of it. */
  panelRef: RefObject<HTMLDivElement | null>;
  children: React.ReactNode;
}) {
  const { t } = useT();
  const [px, setPx] = useState<number>(() => {
    try {
      const raw = localStorage.getItem(SIDEBAR_WIDTH_KEY);
      const parsed = raw ? Number(raw) : NaN;
      return Number.isFinite(parsed)
        ? Math.max(SIDEBAR_MIN_PX, Math.min(SIDEBAR_MAX_PX, parsed))
        : defaultPx;
    } catch {
      return defaultPx;
    }
  });
  const dragRef = useRef<{ startX: number; startPx: number } | null>(null);

  // The width goes to the page's body, the panel's parent, as a CSS variable
  // written straight to the element (`--ow-plan-panel-px`, read by
  // `.ow-plan-body`): the controls of the map, the search and the hints
  // follow the panel at every move of a drag without re-rendering the page.
  // The CSS keeps the map at least --ow-plan-map-min wide beside it. The
  // parent and not a ref of the page: a parent's ref is attached after its
  // children's layout effects have run.
  useLayoutEffect(() => {
    const host = panelRef.current?.parentElement;
    if (!host) return;
    host.style.setProperty("--ow-plan-panel-px", `${px}px`);
    return () => {
      host.style.removeProperty("--ow-plan-panel-px");
    };
  }, [px, panelRef]);

  function persist(next: number) {
    try { localStorage.setItem(SIDEBAR_WIDTH_KEY, String(next)); } catch { /* best-effort */ }
  }

  function onPointerDown(e: React.PointerEvent<HTMLDivElement>) {
    e.preventDefault();
    (e.currentTarget as HTMLDivElement).setPointerCapture(e.pointerId);
    // Start from the width on screen, which the CSS may have narrowed on a
    // small window, so the bar moves under the pointer from the first pixel.
    const shown = panelRef.current?.getBoundingClientRect().width ?? px;
    dragRef.current = { startX: e.clientX, startPx: Math.min(px, Math.round(shown)) };
  }
  function onPointerMove(e: React.PointerEvent<HTMLDivElement>) {
    if (!dragRef.current) return;
    // The panel is on the right, so dragging left widens it.
    const dx = dragRef.current.startX - e.clientX;
    const next = Math.max(SIDEBAR_MIN_PX, Math.min(SIDEBAR_MAX_PX, dragRef.current.startPx + dx));
    setPx(next);
  }
  function onPointerUp(e: React.PointerEvent<HTMLDivElement>) {
    if (dragRef.current) {
      persist(px);
      dragRef.current = null;
    }
    (e.currentTarget as HTMLDivElement).releasePointerCapture?.(e.pointerId);
  }

  return (
    <div ref={panelRef} data-plan-panel="" className="ow-plan-panel absolute z-[500] flex">
      {/* The card: rounded, its content scrolling inside it, so the head of
          the panel (« Départ : … ») follows the rounded top and the legs
          scroll under it within the card. `relative` on the scrolling box,
          like every scroll container (tests/scrollContainers.test.ts). */}
      <div className="ow-plan-panel-card relative flex-1 min-w-0 overflow-hidden flex flex-col">
        <div className="relative flex-1 min-h-0 overflow-y-auto overscroll-contain">{children}</div>
      </div>
      {/* The grab bar: a small grey bar astride the left edge of the card.
          Its target reaches 30 px over the map and 14 px into the card, the
          card's own padding, so it never takes a tap meant for the panel. */}
      <div
        role="separator"
        aria-orientation="vertical"
        aria-label={t("plan.panel.resize")}
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerUp}
        onPointerCancel={onPointerUp}
        className="group absolute top-1/2 -translate-y-1/2 flex items-center cursor-col-resize touch-none"
        style={{ left: -30, width: 44, height: 72 }}
      >
        <span
          className="block rounded-full transition-colors group-hover:bg-[var(--ow-accent)]"
          style={{
            marginLeft: 28,
            width: 5,
            height: 40,
            // Mid grey in both themes, ringed with the card's surface so it
            // reads over a dark chart as over a light one.
            background: "var(--ow-fg-2)",
            boxShadow: "0 0 0 1.5px var(--ow-bg-1)",
          }}
        />
      </div>
    </div>
  );
}

// ── PlanPage ──────────────────────────────────────────────────────────────────

export function PlanPage() {
  const { t } = useT();
  const mapRef = useRef<PlanMapHandle>(null);
  // The bar floating over the top of the map (MapTopBar): framing a route
  // keeps it clear.
  const topBarRef = useRef<HTMLDivElement>(null);
  // From lg up: the panel floating over the map, which framing a route
  // keeps clear of.
  const panelRef = useRef<HTMLDivElement>(null);
  // The plan's pills over the bottom of the map on a phone: null when they
  // are not mounted, and the map then frames down to its edge.
  const mapActionsRef = useRef<HTMLDivElement>(null);
  // The reader's spots, offered by the search before anything is typed.
  const { customSpots } = useCustomSpots();

  const { position: userPosition, status: geolocStatus, attempt: geolocAttempt, locate } = useGeolocation();
  const { view: mapView, onViewChange } = useMapView();
  // Which of the two panel layouts to mount. Same breakpoint the CSS uses, so
  // React and Tailwind can never disagree about which one is on screen.
  const isDesktop = useMediaQuery(LG_MEDIA_QUERY);
  // Touch or click, for the hints laid over the map.
  const pointer = usePointerWording();
  const { enabled: seamarks } = useSeamarks();
  // Zoom handed over by the explore map, used only when no route frames the
  // camera itself. Read once: navigating remounts the page.
  const [handedView] = useState(() => parseMapView(window.location.search));
  // On /plan the user is building a route, so a locate request is always
  // explicit: no first-visit auto-centering here.
  const handleLocate = useCallback(() => {
    locate().then((fix) => {
      if (fix) mapRef.current?.recenter(fix.lat, fix.lon);
    });
  }, [locate]);
  const drawerRef = useRef<DrawerHandle>(null);

  // Everything the three persistence media (this tab's draft, the URL, the
  // cached last simulation) have to say about the page, decided once, in one
  // pure place. `plan/session/initial.ts` carries the precedence table and the
  // freshness rules.
  const [initial] = useState<InitialSession>(() => {
    const url = parsePlanUrl(window.location.search);
    return resolveInitialSession({
      url,
      draft: loadPlanDraft(),
      cache: loadLastSimulation(),
      polarConfig: loadPolarConfig(),
      // The link's engine and efficiency are part of the preferences the
      // cached results must have been computed on.
      configFingerprint: currentConfigFingerprint(isParsedOk(url) ? url.link : null),
      now: Date.now(),
    });
  });

  // The whole domain state of the planner, plus the two computations and the
  // single effect that persists. See plan/session/reducer.ts.
  const { state, actions, isLoading } = usePlanSession(initial);
  // The page itself only needs what the map and the drawer are built on; the
  // panel reads everything else from the context below.
  const {
    waypoints,
    passage,
    complexity,
    windows,
    mode: planMode,
    compareAxis,
    tracks,
    variant,
    returnTo,
    openedTrackId,
    highlightedTrackId,
    selectedLegIdx,
    selectedStepIdx,
    actionTaken,
    isStale,
    trackRequests,
  } = state;

  // While a variant is being drawn, the map's markers are the variant's
  // points and the plan's route is a ghost behind them. Only on the track
  // axis of an open comparison: elsewhere a variant is a leftover.
  const drawing = variant !== null && planMode === "compare" && compareAxis === "tracks";
  const mapWaypoints = drawing ? variant : waypoints;
  const tracksAxis = planMode === "compare" && compareAxis === "tracks";
  const overlays = useMemo(
    () =>
      routeOverlays({
        options: tracks.length > 0 ? tracks : [planAsTrack(waypoints, isStale ? null : passage, isStale ? null : complexity)],
        drawing,
        tracksAxis,
        openedInPlan: planMode === "single" && returnTo === "tracks",
        // On a phone the list marks the plan's option until another is
        // touched: the map draws that one full too, wherever it sits in the
        // list, rather than the first.
        highlightedTrackId:
          highlightedTrackId ??
          (isDesktop ? null : tracks.find((t) => waypointsEqual(t.waypoints, waypoints))?.id ?? null),
        openedTrackId,
      }),
    [tracks, waypoints, passage, complexity, isStale, drawing, tracksAxis, planMode, returnTo, highlightedTrackId, openedTrackId, isDesktop],
  );

  const waypointDepths = useWaypointDepths(mapWaypoints);
  const [archetypes, setArchetypes] = useState<Archetype[]>([]);

  // The passing note under the search, one at a time: what just happened,
  // and « Annuler » for a few seconds when it can be undone (a waypoint
  // removed, the plan cleared by « Nouvel itinéraire »). A note without an
  // undo (« Tracé rétabli ») goes sooner.
  const [notice, setNotice] = useState<{ id: number; text: string; undo?: () => void } | null>(null);
  const noticeSeq = useRef(0);
  const notify = useCallback((text: string, undo?: () => void) => {
    noticeSeq.current += 1;
    setNotice({ id: noticeSeq.current, text, undo });
  }, []);
  useEffect(() => {
    if (!notice) return;
    const timer = setTimeout(() => setNotice(null), notice.undo ? UNDO_MS : NOTICE_MS);
    return () => clearTimeout(timer);
  }, [notice]);
  const handleUndo = useCallback(() => {
    const undo = notice?.undo;
    setNotice(null);
    undo?.();
  }, [notice]);

  // A waypoint removed by a tap on its marker, or by the × badge, is offered
  // back for a few seconds. On touch the tap is the lightest gesture there
  // is, and a point in the middle of a route cannot be put back by hand
  // where it was. Undo re-inserts it at its index, with its coordinates.
  const handleDeleteWaypoint = useCallback(
    (index: number) => {
      const wp = waypoints[index];
      actions.deleteWaypoint(index);
      if (wp) {
        notify(t("plan.map.waypoint.removed", { n: index + 1 }), () =>
          actions.insertWaypoint(index - 1, wp[0], wp[1]),
        );
      }
    },
    [actions, waypoints, notify, t],
  );

  // Back collapses the open leg rather than leaving the planner (issue #300).
  const collapseLeg = useCallback(() => actions.selectLeg(null), [actions]);
  useBackDismiss(selectedLegIdx !== null, collapseLeg);
  // And closes the comparison, back to the plan under it; a variant being
  // drawn is dropped first.
  useBackDismiss(planMode === "compare" && !drawing, actions.closeCompare);
  useBackDismiss(drawing, actions.cancelVariant);

  useEffect(() => {
    fetchArchetypes().then(setArchetypes).catch(() => {});
  }, []);

  // Fresh-results signal for the mobile drawer's fit-to-results behaviour
  // (see ResizableMobileDrawer). New identity whenever results land — fresh
  // fetch, window drill-down, cache hydration at mount — or the user toggles
  // between two filled modes, so the drawer re-fits on the view it switched
  // to. Gated on isLoading because the filled view (and its anchor) only
  // exists once loading ends.
  //
  // On the route axis the results are the options, and they land when the
  // last of their computations does (a finished variant, a recomputation):
  // the drawer then opens on the list, as it opens on a plan.
  const tracksPending = Object.keys(trackRequests).length > 0;
  const resultsFitKey = useMemo(() => {
    if (isLoading) return null;
    const filled =
      planMode === "single"
        ? !!passage
        : compareAxis === "tracks"
          ? !drawing && !tracksPending && tracks.length > 0
          : !!windows && windows.length > 0;
    return filled ? {} : null;
    // `tracks.length`, not `tracks`: a route edit empties the options with a
    // new array, and refitting the drawer on every point moved would undo
    // its fold to the « La route a changé » banner (see `foldTo`).
  }, [passage, windows, planMode, isLoading, compareAxis, drawing, tracksPending, tracks.length]);

  // On a phone or a tablet, the screen stays on while a computed plan is on
  // screen (the settings can turn it off, and the plan follows at once); a
  // computer is left alone. Same notion of "a result" as above, but not
  // gated on loading: a recomputation keeps the previous plan in view. A
  // plan gone stale (route edited since) hides its details: no need.
  const { enabled: keepAwakeEnabled } = useKeepAwakePreference();
  const keepAwakeApplies = useKeepAwakeApplies();
  const showingPlan =
    planMode === "single"
      ? !!passage && !isStale
      : compareAxis === "tracks"
        ? !drawing && tracks.length > 0
        : !!windows && windows.length > 0;
  useKeepScreenOn(keepAwakeApplies && keepAwakeEnabled && showingPlan);

  // The short steps of the mobile drawer, fitted to what they hold rather
  // than to a fixed slot: nothing drawn yet, a route with nothing asked yet,
  // a variant being drawn. New identity when one of them is entered.
  const compactStep = waypoints.length < 2 || !actionTaken;
  const contentFitKey = useMemo(
    () => (!isLoading && (compactStep || drawing) ? {} : null),
    [isLoading, compactStep, drawing],
  );

  // Memoised: PlanMap keys an effect on this tuple, and a fresh one on every
  // render made it destroy and redraw the highlight polyline each time a
  // slider ticked.
  const legRanges = useMemo(
    () => (passage ? computeLegSegmentRanges(passage.segments, waypoints) : []),
    [passage, waypoints],
  );
  const highlightedSegmentRange = useMemo(
    () => (selectedLegIdx != null ? legRanges[selectedLegIdx] ?? null : null),
    [selectedLegIdx, legRanges],
  );
  // The step open in the panel, as an index into the passage's segments.
  const focusedSegmentIdx = focusedSegmentIndex(legRanges, selectedLegIdx, selectedStepIdx);

  // A leg opened on a phone: the drawer rises to its detail and the map
  // frames it; closed, both go back (`useOpenLegFrame`). The leg's points
  // are its steps' ends, which follow a route the server retraced as well.
  const openLegPoints = useMemo((): [number, number][] | null => {
    if (selectedLegIdx === null || !passage) return null;
    const range = legRanges[selectedLegIdx];
    const steps = range ? passage.segments.slice(range[0], range[1]) : [];
    if (steps.length === 0) {
      const a = waypoints[selectedLegIdx];
      const b = waypoints[selectedLegIdx + 1];
      return a && b ? [a, b] : null;
    }
    return [
      [steps[0].start.lat, steps[0].start.lon],
      ...steps.map((seg): [number, number] => [seg.end.lat, seg.end.lon]),
    ];
  }, [selectedLegIdx, passage, legRanges, waypoints]);
  useOpenLegFrame({
    active: !isDesktop && planMode === "single" && !!passage && !isStale && !drawing,
    legIdx: selectedLegIdx,
    legPoints: openLegPoints,
    routePoints: waypoints,
    planKey: passage,
    drawerRef,
    mapRef,
    topBarRef,
  });

  // Route edited after a result, on a phone: the « La route a changé »
  // banner heads the drawer, which folds to it (`foldTo`) and goes back to
  // its height once the route is computed again. Only for the route: a
  // plan gone stale by its departure or its boat leaves the drawer as it is,
  // under the finger that is moving the slider.
  const routeStale = !isDesktop && planMode === "single" && !!passage && isRouteStale(state);

  // Desktop: the panel scrolls back to its top, where Recalculer is, when
  // the plan goes stale. A phone does it as it folds.
  useEffect(() => {
    if (isStale && isDesktop) drawerRef.current?.scrollToTop();
  }, [isStale, isDesktop]);

  // Everything the resolved session could seed synchronously already is, in
  // `createInitialState`, the address bar included when the cache supplied
  // the route: the session writes it as its first persist command, before
  // the layers above push their history entries. What is left is computing
  // when nothing usable could be restored.
  useEffect(() => {
    if (initial.mount.fetch === "single") actions.compute();
    else if (initial.mount.fetch === "sweep") actions.computeWindows();
    else if (initial.mount.fetch === "tracks") {
      for (const track of initial.tracks) if (!track.passage) actions.computeTrack(track.id);
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // The camera frames the route only at the user's explicit request
  // (Calculer / Comparer), never on a waypoint placement. The frame itself is
  // taken once the results are on screen rather than when the request is
  // made: on mobile the drawer fits itself to the results in the frame they
  // land (see ResizableMobileDrawer), so a fit taken at request time was
  // measured on a map the drawer then resized under it, and the route ended
  // up hidden or off-centre (#392). The flag carries the request across the
  // fetch; a results identity that changes for another reason (mode toggle,
  // window drill-down, cache hydration at mount) leaves the camera alone.
  const frameOnResultsRef = useRef(false);

  const handleRefetch = useCallback(() => {
    frameOnResultsRef.current = true;
    actions.compute();
  }, [actions]);

  const handleCompareFetch = useCallback(() => {
    frameOnResultsRef.current = true;
    actions.computeWindows();
  }, [actions]);

  // The route axis has no single button to hook: a variant finished in the
  // panel and a « Calculer » on stale options both start route computations.
  // Their start is the request, so the camera frames the options when they
  // have all come back.
  const wasPendingRef = useRef(tracksPending);
  useEffect(() => {
    if (tracksPending && !wasPendingRef.current) frameOnResultsRef.current = true;
    wasPendingRef.current = tracksPending;
  }, [tracksPending]);

  // A link to several departures names the one it chose: that slot is brought
  // into view when the list first lands, wherever it sits in it. Two frames
  // later, after the drawer's own fit has settled its height and its scroll.
  const revealSlotRef = useRef(initial.fromCompareLink && initial.compareAxis === "slots");
  useEffect(() => {
    if (resultsFitKey == null || !revealSlotRef.current) return;
    let raf = requestAnimationFrame(() => {
      raf = requestAnimationFrame(() => {
        revealSlotRef.current = false;
        const row = document.querySelector<HTMLElement>("[data-plan-slot]");
        if (!row) return;
        // No further than needed, and clear of the foot that covers the list:
        // what sits above it (a route adjusted to stay at sea) stays in sight.
        const foot = document.querySelector<HTMLElement>("[data-choice-foot]");
        row.style.scrollMarginBottom = `${foot?.offsetHeight ?? 0}px`;
        row.scrollIntoView({ block: "nearest" });
      });
    });
    return () => cancelAnimationFrame(raf);
  }, [resultsFitKey]);

  // One exception to « only at the user's request »: a route these results
  // retraced at sea (see `framesOnResults`), whose far side otherwise sat
  // outside the frame until a reload. The repair lands in the same update as
  // its results: this effect still sees the repair the page last knew, and
  // the one below, which runs after it, records the new one.
  const knownRepairRef = useRef(state.routeRepair);

  useEffect(() => {
    const frames = framesOnResults(
      frameOnResultsRef.current,
      state.routeRepair,
      knownRepairRef.current,
    );
    if (resultsFitKey == null || !frames) return;
    frameOnResultsRef.current = false;
    // One frame later, like the drawer's own fit: the two run in the order
    // they were scheduled, the drawer's first, so the map is measured at the
    // height the drawer settled on.
    // On the route axis, every option is in the frame: a variant may sail
    // well off the plan's line, and the point is to see them side by side.
    const extra = tracksAxis ? overlays.map((o) => o.waypoints) : [];
    const raf = requestAnimationFrame(() => mapRef.current?.fitToWaypoints(extra));
    return () => cancelAnimationFrame(raf);
    // Keyed on the results only: an overlay change (a highlight) must not
    // move the camera.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [resultsFitKey]);

  // After the framing effect, on purpose (see `knownRepairRef`). A repair
  // that changes without new results (an option picked on the route axis,
  // « Revenir à mon tracé ») is recorded here and frames nothing.
  useEffect(() => {
    knownRepairRef.current = state.routeRepair;
  }, [state.routeRepair]);

  if (initial.urlError !== null) {
    return (
      <div
        className="ow-app-screen flex flex-col items-center justify-center px-6"
        style={{ background: "var(--ow-bg-0)", color: "var(--ow-fg-0)" }}
      >
        <div className="max-w-sm text-center space-y-4">
          <p className="text-4xl">⚓</p>
          <h1 className="text-xl font-bold">{t("plan.page.urlError.title")}</h1>
          <p className="text-sm leading-relaxed" style={{ color: "var(--ow-fg-1)" }}>{initial.urlError}</p>
          <a
            href={`/${mapViewQuery(mapView)}`}
            className="inline-block mt-4 px-4 py-2 rounded-xl text-sm font-semibold transition-colors"
            style={{ background: "var(--ow-accent)", color: "var(--ow-on-accent)" }}
          >
            {t("plan.page.urlError.back")}
          </a>
        </div>
      </div>
    );
  }

  return (
    <PlanProvider
      value={{ state, actions, archetypes, isLoading, compute: handleRefetch, computeWindows: handleCompareFetch, notify }}
    >
    <div
      className="ow-app-screen flex flex-col overflow-hidden"
      style={{ background: "var(--ow-bg-0)", color: "var(--ow-fg-0)" }}
    >
      {/* Body, without a header: the map runs to the top of the screen,
          under the status bar in the apps, and the menu, the search and the
          settings float over it (MapTopBar, below). On a phone the body is
          only the map, and it keeps the height the bar and its column of
          controls need: a drawer pulled to the top used to bring it to
          nothing, and the chart toggle and the locate button then spilled
          over the drawer; in landscape the two sat on top of each other (QA
          of 1.15.0, #579). The drawer is the part of the column that gives
          way (see ResizableMobileDrawer). */}
      <div
        className={`flex-1 min-h-0 flex flex-col ${isDesktop ? "relative ow-plan-body" : "ow-map-min-height"}`}
      >
        {/* Map — full height on mobile; on desktop the whole window, the
            panel floating over its right side (FloatingDesktopPanel). */}
        <div className="flex-1 min-h-0 relative">
          <PlanMap
            ref={mapRef}
            waypoints={mapWaypoints}
            // Only feed the condition-colored segments in single mode. In
            // compare mode there's no single "the conditions" to color by (each
            // window differs), and `passage` lags the route once it's edited
            // there — drawing its stale segments left earlier waypoints floating
            // off a route that no longer matched the markers (#152 follow-up).
            // Compare mode falls back to a neutral line through the live
            // waypoints, so the drawn route always matches what's computed.
            segments={planMode === "single" && !drawing ? passage?.segments : undefined}
            isStale={drawing ? false : isStale}
            // Drawing a variant: every gesture edits the variant, not the plan.
            onWptMove={drawing ? actions.moveVariantPoint : actions.moveWaypoint}
            onWptAdd={drawing ? actions.insertVariantPoint : waypoints.length >= 2 ? actions.insertWaypoint : undefined}
            onWptDelete={drawing ? actions.deleteVariantPoint : handleDeleteWaypoint}
            onMapClick={drawing ? actions.addVariantPoint : actions.appendWaypoint}
            overlays={overlays}
            hideBaseRoute={tracksAxis && !drawing}
            lockedEnds={drawing}
            initialCenter={initial.center}
            userPosition={userPosition}
            onViewChange={onViewChange}
            initialZoom={handedView?.zoom ?? null}
            showSeamarks={seamarks}
            depths={waypointDepths}
            highlightedSegmentRange={drawing ? null : highlightedSegmentRange}
            focusedSegmentIdx={drawing ? null : focusedSegmentIdx}
            // At the top of the column of the map's controls along the right
            // edge, under the settings button of the bar, the locate button
            // at the bottom; the hints and the framing of a route keep clear
            // of that column (#470, components/mapControlsLayout.ts). Mouse
            // and trackpad only, and only on a map tall enough to hold them
            // above the locate button. The sea marks have no button: they
            // are a setting (Réglages > Carte).
            zoomButtons={{ className: "ow-chrome-right ow-chrome-slot-1", clearanceBelow: ZOOM_CLEARANCE_BELOW_PX }}
            topInsetRef={topBarRef}
            rightInsetRef={isDesktop ? panelRef : undefined}
            bottomInsetRef={mapActionsRef}
          />
          {/* Scale of the track's tints, once a passage is drawn. Wide
              screens only: on a phone the map is a strip above the drawer,
              and the scale would sit on the route it explains. Bottom left,
              the one corner nothing else owns. */}
          {isDesktop && planMode === "single" && !drawing && passage && !isStale && (
            <WindScaleLegend className="bottom-4 left-3" />
          )}
          {/* The plan's two actions on a phone, bottom left: « Comparer »
              and « Nouvel itinéraire ». From lg up the panel keeps its own
              buttons. */}
          {!isDesktop && planMode === "single" && !drawing && waypoints.length >= 2 && (
            <PlanMapActions topBarRef={topBarRef} rootRef={mapActionsRef} />
          )}
          {/* Locate FAB — bottom right of the map container, which shrinks as
              the mobile drawer is dragged up, so the button follows it.
              16 px above the drawer edge, the reference gap reused on the
              home overlay. */}
          <LocateButton
            status={geolocStatus}
            attempt={geolocAttempt}
            onClick={handleLocate}
            className="bottom-4 ow-chrome-right"
          />
          {/* Hint overlay while drawing a variant between the plan's ends */}
          {drawing && (
            <div className="absolute ow-map-hint bottom-4 z-[400] flex justify-center pointer-events-none">
              <div
                className="px-4 py-2 rounded-xl text-sm font-medium text-center text-balance"
                style={{ background: "var(--ow-surface-glass)", backdropFilter: "blur(8px)", border: "1px solid var(--ow-line-2)", color: "var(--ow-fg-1)" }}
              >
                {t(`panel.tracks.drawing.hint.${pointer}`)}
              </div>
            </div>
          )}
          {/* Hint overlay while building the route. Both hints keep out of
              the column of controls on the right, and of the panel on a
              wide screen (.ow-map-hint): at 360 px the German and Italian
              ones ran under the locate button (#579). Centred in what is
              left rather than on the map, so a short hint keeps to one line
              on a phone. */}
          {!drawing && waypoints.length < 2 && (
            <div className="absolute ow-map-hint bottom-4 z-[400] flex justify-center pointer-events-none">
              <div
                className="px-4 py-2 rounded-xl text-sm font-medium text-center text-balance"
                style={{ background: "var(--ow-surface-glass)", backdropFilter: "blur(8px)", border: "1px solid var(--ow-line-2)", color: "var(--ow-fg-1)" }}
              >
                {waypoints.length === 0
                  ? t(`plan.page.hint.placeStart.${pointer}`)
                  : t(`plan.page.hint.drawRoute.${pointer}`)}
              </div>
            </div>
          )}
          {/* Menu, search and settings, floating over the top of the map,
              after everything else on it so they paint over it. On the
              planner the route being drawn is the strongest statement of
              where the user is working, so the first waypoint outranks the
              GPS fix as the search reference. The camera travels with the
              menu's links so going back to the forecast leaves the map
              where it is. Under the bar, in its middle: the way back to the
              comparison a slot was opened from, while it is still open
              behind the plan, and the undo offer after a waypoint removal. */}
          <MapTopBar
            current="plan"
            mapQuery={mapViewQuery(mapView)}
            barRef={topBarRef}
            onSelectSpot={(spot) => mapRef.current?.recenter(spot.latitude, spot.longitude)}
            nearLat={waypoints[0]?.[0] ?? userPosition?.lat ?? mapView?.lat ?? null}
            nearLon={waypoints[0]?.[1] ?? userPosition?.lon ?? mapView?.lon ?? null}
            savedSpots={customSpots}
            under={
              <>
                <ReturnBanner />
                {notice && (
                  // Discreet: 30 px on screen, the « Annuler » reaching
                  // 44 px under the finger past the note's own edges.
                  <div
                    key={notice.id}
                    role="status"
                    className="ow-fade pointer-events-auto max-w-full flex items-center gap-2.5 min-h-[30px] px-3 py-0.5 rounded-[15px] text-[12.5px] font-medium"
                    style={{
                      background: "var(--ow-surface-glass)",
                      backdropFilter: "blur(8px)",
                      border: "1px solid var(--ow-line)",
                      boxShadow: "var(--ow-shadow-1)",
                      color: "var(--ow-fg-1)",
                      lineHeight: 1.3,
                    }}
                  >
                    <span>{notice.text}</span>
                    {notice.undo && (
                      <button
                        type="button"
                        onClick={handleUndo}
                        className="shrink-0 h-11 -my-[9px] -mr-2 px-2 font-bold underline underline-offset-[3px]"
                        style={{ color: "var(--ow-accent)" }}
                      >
                        {t("plan.map.waypoint.undo")}
                      </button>
                    )}
                  </div>
                )}
              </>
            }
          />
        </div>

        {/* Desktop panel — floating over the map, user-resizable via the
            bar on its left edge. Mounted only above `lg`: both layouts used
            to be in the DOM at all times with one hidden by CSS, so every
            state tick rendered the panel twice, re-read ow_polar_config_v1
            twice, and every button of the planner existed twice for
            assistive technology. */}
        {isDesktop && (
          <FloatingDesktopPanel defaultPx={384} panelRef={panelRef}>
            <PlanSidebar />
          </FloatingDesktopPanel>
        )}
      </div>

      {/* Mobile drawer — below map. Fitted to its content in the short
          steps (nothing drawn, route with nothing asked, variant being
          drawn), so the map keeps the room; opened to a full slot once
          something was asked, then fitted to the results. The drag handle
          still lets the user override at any time.
          Its head carries the totals of a computed passage, single mode
          only. Hidden as soon as the route was edited without recalculating:
          stale totals would contradict the "Recalculer" hint in the drawer.
          Complexity is read from the colored route itself. */}
      {!isDesktop && (
        <ResizableMobileDrawer
          ref={drawerRef}
          defaultVh={passage ? 38 : 60}
          targetVh={compactStep || drawing ? undefined : 65}
          resultsFitKey={resultsFitKey}
          contentFitKey={contentFitKey}
          foldTo={routeStale ? "[data-stale-banner]" : null}
          head={passage && planMode === "single" && !isStale ? <StatBand passage={passage} /> : null}
        >
          <PlanSidebar />
        </ResizableMobileDrawer>
      )}
    </div>
    </PlanProvider>
  );
}
