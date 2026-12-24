// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

/**
 * The state machine behind `/plan`.
 *
 * `PlanPage` used to hold twenty `useState` and drive them from a dozen
 * handlers and four effects. Three consequences, all of them user-visible:
 *
 * - **A race.** `doFetch` had no cancellation and no request id. Dragging a
 *   waypoint while a computation was in flight set `isStale`, then the reply
 *   landed, cleared it, and the old passage was displayed as fresh *and*
 *   persisted next to the new waypoints (annexe B, C1).
 * - **A shared spinner.** One `isLoading` for both the single computation and
 *   the sweep, so either one blanked the whole panel.
 * - **Scattered persistence.** URL rewrites, cache writes and draft writes
 *   happened from five different call sites, each with its own idea of when.
 *
 * Everything below is pure and tested without a DOM. The impure half (fetches,
 * abort controllers, localStorage, the address bar) lives in
 * `usePlanSession.ts` and only ever talks to this module through actions and
 * through the `persist` command the reducer emits.
 *
 * ## Ignoring a result that no longer applies
 *
 * Two independent guards, both needed:
 *
 * - `pending.id` vs the action's `requestId` drops the reply of a computation
 *   that a newer one has already replaced.
 * - `pending.editSeq` vs `editSeq` drops the reply of a computation whose
 *   inputs the user has edited since. `editSeq` is bumped by exactly the
 *   actions that mark the plan stale, so a change that does not invalidate a
 *   result (picking a mode, moving the sweep range) does not throw it away.
 *
 * A dropped reply clears the spinner and changes nothing else: `isStale` is
 * already true, so the panel is already offering « Recalculer ».
 */

import type {
  PassageReport,
  ComplexityScore,
  Notice,
  PassageWindow,
  RepairedRoute,
} from "../types";
import type { PlanMode, TimeAnchor } from "../ModeToggle";
import { isPlanDeparture, passageAt, type CompareAxis, type SweepParams } from "../compare/slots";
import {
  addVariantPoint,
  isVariantComplete,
  startVariant,
  MAX_TRACKS,
  PLAN_TRACK_ID,
  repairedWaypoints,
  type RouteRepair,
  type Track,
} from "../compare/tracks";
import { buildPlanUrl, type LinkSettings, type PlanCompare } from "../parseUrl";
import { waypointsEqual } from "../lastSimulation";
import type { InitialSession } from "./initial";
import { toNaiveLocal } from "../../domain/datetime";

export type FetchKind = "single" | "sweep";

/** A write the imperative shell owes the outside world. Emitted by the
    reducer, applied once by the persistence effect. `seq` makes each command
    identifiable so a re-render can never replay one. */
export interface PersistCommand {
  seq: number;
  /** Address of the plan, when the committed one moved. The shell adds the
      comparison on screen to it (`comparisonOnScreen`). */
  url?: string;
  /** `ow_last_simulation_v1`, when a result was committed or discarded. */
  cache?: CacheWrite;
}

export type CacheWrite =
  | { kind: "clear" }
  | {
      kind: "single";
      waypoints: [number, number][];
      archetype: string;
      configFingerprint: string;
      departure: string;
      passage: PassageReport;
      complexity: ComplexityScore;
      forecastUpdatedAt: string;
      /** Drill-down from a window inherits the fingerprint of the sweep that
          produced it: it is metadata reshuffling, not a new run. */
      inheritFingerprint?: boolean;
    }
  | {
      kind: "compare";
      waypoints: [number, number][];
      archetype: string;
      configFingerprint: string;
      sweepEarliest: string;
      sweepLatest: string;
      sweepIntervalHours: number;
      windows: PassageWindow[];
      metaWarnings: Notice[];
      forecastUpdatedAt: string;
      /** The plan's own passage, when this sweep is what computed it. */
      plan?: {
        departure: string;
        passage: PassageReport;
        complexity: ComplexityScore;
        forecastUpdatedAt: string;
      };
    };

export interface PlanState {
  // ── inputs ────────────────────────────────────────────────────────────────
  waypoints: [number, number][];
  /** The route the current edits are edits *of*: the seed at mount, then the
      route of every computation that lands. Only the draft reads it, to say
      which URL it may outrank (`plan/draft.ts`). */
  originWaypoints: [number, number][];
  archetype: string;
  /** Naive local "YYYY-MM-DDTHH:MM". A target arrival in `arrival` anchor. */
  departure: string;
  timeAnchor: TimeAnchor;
  /** "single" is the plan itself; "compare" is « Comparer ce trajet » open
      over it, on `compareAxis`. Kept as a mode for the draft and the cache,
      which have persisted it under this name since before the comparison
      became a screen of the plan rather than a sibling of it. */
  mode: PlanMode;
  /** Which of the two things a trip is made of varies: the departure (the
      sweep, read as slots) or the track (variants drawn on the map). Chosen
      at the door; changing it means going back to the plan. */
  compareAxis: CompareAxis;
  sweepEarliest: string;
  sweepLatest: string;
  sweepIntervalHours: number;
  /** The server repaired the route of the last computation (it crossed
      land): the route as drawn and what changed. The route on screen is the
      repaired one; « Revenir à mon tracé » puts this one back. Null
      otherwise, and dropped by any edit of the route. */
  routeRepair: RouteRepair | null;
  /** « Revenir à mon tracé » was chosen: this route is computed as drawn,
      never repaired, until the reader edits it. */
  repairDeclined: boolean;
  /** Engine and efficiency the `/plan` link imposes on this plan, over the
      /config preferences, or null. Carried on every rewrite of the address
      bar until « Revenir à mes réglages » drops them. */
  link: LinkSettings | null;

  // ── results ───────────────────────────────────────────────────────────────
  passage: PassageReport | null;
  complexity: ComplexityScore | null;
  windows: PassageWindow[] | null;
  metaWarnings: Notice[];
  /** The date of the forecast behind `passage`, and of the one behind
      `windows`: a result keeps its own, whichever was computed last. */
  forecastUpdatedAt: string | null;
  windowsUpdatedAt: string | null;

  // ── ui ────────────────────────────────────────────────────────────────────
  /** Expanded leg in the filled view; also drives the map highlight. */
  selectedLegIdx: number | null;
  /** Step of the expanded leg shown in detail, null for the leg average. Also
      drives the focus dot on the map. Follows the leg: any change of leg, of
      route or of result drops it. */
  selectedStepIdx: number | null;
  /** Mobile: the user went past the compact step (asked for a computation,
      opened the form or the comparison), so the panel can open full height. */
  actionTaken: boolean;
  /** The comparison a slot or a track was opened from, while the reader looks
      at it in the plan: the map keeps a way back to it. Null once the plan is
      kept, the route edited, or the comparison reopened. */
  returnTo: CompareAxis | null;

  // ── the track axis ────────────────────────────────────────────────────────
  /** The options: the plan's own track first, then the variants drawn on
      the map. Empty until a first variant is finished; the plan alone is
      then the only option, read straight from the plan. */
  tracks: Track[];
  /** The variant being drawn, the plan's two ends included, or null. */
  variant: [number, number][] | null;
  /** The departure or the boat changed since the tracks were computed. */
  tracksStale: boolean;
  /** The option loaded in the plan, while `returnTo` is "tracks". */
  openedTrackId: string | null;
  /** The option the list points at, drawn full while the others dim. */
  highlightedTrackId: string | null;
  /** On a phone, the option touched in the list and not retained yet: shown
      on the map, the plan unchanged until « Retenir ». Null when the
      selection is the plan's own option. */
  pendingTrackId: string | null;
  /** The same on the departure axis: the departure (`PassageWindow.departure`)
      of the slot touched in the list and not retained yet. Null when the
      selection is the plan's own departure. */
  pendingWindowAt: string | null;
  /** In flight, per track. Same two guards as `pending`. */
  trackRequests: Record<string, { id: number; editSeq: number }>;
  /** Edits not yet computed. */
  isStale: boolean;
  apiError: string | null;
  /** The backend was asleep: the same request goes again by itself at `at`
      (epoch ms). Null outside that wait. usePlanSession owns the timer. */
  retry: { at: number; attempt: number; max: number } | null;

  // ── in flight ─────────────────────────────────────────────────────────────
  /** `actionTaken` is the reader's step before asking, put back when the
      request could not go out for want of a network (FETCH_OFFLINE). */
  pending: { id: number; kind: FetchKind; editSeq: number; actionTaken?: boolean } | null;
  /** Bumped by every action that marks the plan stale. See the module doc. */
  editSeq: number;

  // ── commands for the shell ────────────────────────────────────────────────
  persist: PersistCommand | null;
  persistSeq: number;
}

export type PlanAction =
  // The four route edits are named rather than carrying a ready-made array:
  // the reducer applies them to its own state, so two clicks landing in the
  // same frame can never make the second overwrite the first.
  | { type: "WAYPOINT_APPENDED"; lat: number; lon: number }
  | { type: "WAYPOINT_MOVED"; index: number; lat: number; lon: number }
  | { type: "WAYPOINT_INSERTED"; afterIndex: number; lat: number; lon: number }
  | { type: "WAYPOINT_DELETED"; index: number }
  | { type: "ARCHETYPE_CHANGED"; archetype: string }
  | { type: "DEPARTURE_CHANGED"; departure: string }
  | { type: "TIME_ANCHOR_CHANGED"; timeAnchor: TimeAnchor }
  /** The door in the plan, or the return from an option. `sweep` seeds the
      window when the shell decided the comparison has nothing fresh to show:
      the reducer cannot know the clock the horizon is counted from. */
  | { type: "COMPARE_OPENED"; axis: CompareAxis; sweep?: SweepParams }
  | { type: "COMPARE_CLOSED" }
  /** « Garder » on the return banner: this option is the plan now. */
  | { type: "PLAN_KEPT" }
  /** Mobile: the compact step gives way to the form without computing. */
  | { type: "FORM_OPENED" }
  /** « Revenir à mes réglages »: the link's settings go, the /config ones
      apply again. The shell recomputes. */
  | { type: "LINK_SETTINGS_CLEARED" }
  // The variant being drawn: the plan's ends, and points between them.
  | { type: "VARIANT_STARTED" }
  | { type: "VARIANT_POINT_ADDED"; lat: number; lon: number }
  | { type: "VARIANT_POINT_MOVED"; index: number; lat: number; lon: number }
  | { type: "VARIANT_POINT_INSERTED"; afterIndex: number; lat: number; lon: number }
  | { type: "VARIANT_POINT_DELETED"; index: number }
  | { type: "VARIANT_CANCELLED" }
  /** The variant becomes an option; the shell computes it. */
  | { type: "VARIANT_FINISHED"; id: string; createdAt: string }
  | { type: "TRACK_STARTED"; trackId: string; requestId: number }
  | {
      type: "TRACK_COMPUTED";
      trackId: string;
      requestId: number;
      configFingerprint: string;
      passage: PassageReport;
      complexity: ComplexityScore;
      forecastUpdatedAt: string;
      repairedRoute?: RepairedRoute;
    }
  | { type: "TRACK_FAILED"; trackId: string; requestId: number; error: string }
  /** A row of the track axis: that option is the plan now, the comparison
      kept behind it. */
  | { type: "TRACK_OPENED"; id: string; configFingerprint: string }
  /** Same, without leaving the comparison: the option becomes the route
      the plan and the departure axis are about. */
  | { type: "TRACK_SELECTED"; id: string; configFingerprint: string }
  /** An option goes; the one the plan is on cannot. */
  | { type: "TRACK_REMOVED"; id: string }
  /** On a phone, an option touched in the list: shown, not yet retained.
      Null, or the plan's own option, goes back to the plan's. */
  | { type: "TRACK_PENDING"; id: string | null }
  /** On a phone, a slot touched in the list, by its departure: shown, not
      yet retained. Null, or the plan's own departure, goes back to it. */
  | { type: "WINDOW_PENDING"; at: string | null }
  | { type: "TRACK_HIGHLIGHTED"; id: string | null }
  | { type: "SWEEP_CHANGED"; earliest?: string; latest?: string; intervalHours?: number }
  | { type: "LEG_SELECTED"; index: number | null }
  | { type: "STEP_SELECTED"; index: number | null }
  | { type: "FETCH_STARTED"; requestId: number; kind: FetchKind }
  | {
      type: "FETCH_SUCCEEDED";
      requestId: number;
      kind: "single";
      configFingerprint: string;
      passage: PassageReport;
      complexity: ComplexityScore;
      forecastUpdatedAt: string;
      /** The route the server planned instead, when it repaired it. */
      repairedRoute?: RepairedRoute;
    }
  | {
      type: "FETCH_SUCCEEDED";
      requestId: number;
      kind: "sweep";
      configFingerprint: string;
      windows: PassageWindow[];
      metaWarnings: Notice[];
      forecastUpdatedAt: string;
      repairedRoute?: RepairedRoute;
    }
  | { type: "FETCH_FAILED"; requestId: number; error: string }
  /** The request could not go out, the browser reporting no network: not an
      error to show (the page says it in passing), the panel goes back to
      where it was before the request, ready to be asked again. */
  | { type: "FETCH_OFFLINE"; requestId: number }
  /** « Revenir à mon tracé »: the route drawn comes back, to be computed as
      drawn. The shell recomputes. */
  | { type: "ROUTE_REPAIR_REVERTED" }
  | { type: "FETCH_RETRY_SCHEDULED"; requestId: number; at: number; attempt: number; max: number }
  | {
      type: "WINDOW_SELECTED";
      window: PassageWindow;
      /** Naive local departure of the picked window. */
      departure: string;
      configFingerprint: string;
    }
  | {
      type: "RESET";
      /** Impure defaults, resolved by the shell: /config boat and the clock. */
      archetype: string;
      departure: string;
      sweepLatest: string;
    }
  /** « Annuler » after « Nouvel itinéraire »: the plan as it was before the
      reset comes back whole, its route, its results and its departure. */
  | { type: "PLAN_RESTORED"; snapshot: PlanState; configFingerprint: string };

/** Seed the machine from the resolved initial session (`initial.ts`).

    When the cache supplied the route, or the link opened on a comparison,
    the address bar is synced with it as the first persist command, so reload and share work. A command rather
    than a write from the page: the session applies it in the layout phase,
    before the layers of the page (`useBackDismiss`) push their history
    entries. Written after them, the rewrite landed on the entry of a
    comparison restored at mount and wiped the token that let it pop the
    entry when it closed, and the next back press did nothing visible. */
export function createInitialState(initial: InitialSession): PlanState {
  const persist: PersistCommand | null = initial.mount.rewriteUrl
    ? {
        seq: 1,
        url: buildPlanUrl(initial.waypoints, initial.departure, initial.archetype, initial.link),
      }
    : null;
  return {
    waypoints: initial.waypoints,
    originWaypoints: initial.originWaypoints,
    archetype: initial.archetype,
    departure: initial.departure,
    timeAnchor: initial.timeAnchor,
    mode: initial.mode,
    compareAxis: initial.compareAxis,
    sweepEarliest: initial.sweepEarliest,
    sweepLatest: initial.sweepLatest,
    sweepIntervalHours: initial.sweepIntervalHours,
    link: initial.link,
    routeRepair: null,
    repairDeclined: false,
    passage: initial.passage,
    complexity: initial.complexity,
    windows: initial.windows,
    metaWarnings: initial.metaWarnings,
    forecastUpdatedAt: initial.forecastUpdatedAt,
    windowsUpdatedAt: initial.windowsUpdatedAt,
    selectedLegIdx: null,
    selectedStepIdx: null,
    actionTaken: initial.actionTaken,
    returnTo: null,
    tracks: initial.tracks,
    variant: null,
    tracksStale: initial.tracksStale,
    openedTrackId: null,
    highlightedTrackId: null,
    pendingTrackId: null,
    pendingWindowAt: null,
    trackRequests: {},
    isStale: initial.isStale,
    apiError: null, retry: null,
    pending: null,
    editSeq: 0,
    persist,
    persistSeq: persist ? persist.seq : 0,
  };
}

/** An edit that invalidates any result: bumps `editSeq` and marks the plan
    stale. The expanded leg survives: only a route change makes its segment
    indices meaningless, and collapsing the card on every slider tick would be
    a nuisance. */
function edited(state: PlanState, patch: Partial<PlanState>): PlanState {
  return {
    ...state,
    // The tracks were computed on the departure and the boat as they were.
    tracksStale: state.tracks.length > 0 ? true : state.tracksStale,
    ...patch,
    isStale: true,
    editSeq: state.editSeq + 1,
  };
}

/** The track axis, emptied: the options were drawn between the ends of a
    route that no longer exists. */
const NO_TRACKS = {
  tracks: [] as Track[],
  variant: null,
  tracksStale: false,
  openedTrackId: null,
  highlightedTrackId: null,
  pendingTrackId: null,
  trackRequests: {} as Record<string, { id: number; editSeq: number }>,
};

/** Any change to the route. Beyond the usual invalidation it drops the
    expanded leg, whose segment indices are about to stop meaning anything. */
function routeEdited(state: PlanState, waypoints: [number, number][]): PlanState {
  return edited(state, {
    waypoints,
    selectedLegIdx: null,
    selectedStepIdx: null,
    // The comparison behind the plan was about the route as it was: nothing
    // to go back to once it moved, and no variant shares its ends any more.
    returnTo: null,
    ...NO_TRACKS,
    // The reader's own route now: the next computation may repair it again.
    routeRepair: null,
    // The slots were swept on the route as it was.
    pendingWindowAt: null,
    repairDeclined: false,
    // Dropping back under two waypoints rewinds the mobile panel to its
    // compact step, so reaching two again offers the choice again. Going
    // back up does not restore it on its own: only a tap in the panel does.
    actionTaken: waypoints.length < 2 ? false : state.actionTaken,
  });
}

function withPersist(state: PlanState, cmd: Omit<PersistCommand, "seq">): PlanState {
  const seq = state.persistSeq + 1;
  return { ...state, persistSeq: seq, persist: { seq, ...cmd } };
}

/** Whether a reply belongs to the computation currently in flight, and
    whether the plan it describes is still the one on screen. */
function verdict(
  state: PlanState,
  requestId: number,
): "superseded" | "outdated" | "applies" {
  const pending = state.pending;
  if (pending === null || pending.id !== requestId) return "superseded";
  return pending.editSeq === state.editSeq ? "applies" : "outdated";
}

/** The route a computation was planned on, and the repair to remember: the
    server's repaired route when it sent one, else the route on screen. */
function plannedRoute(
  state: PlanState,
  repaired: RepairedRoute | undefined,
): { waypoints: [number, number][]; routeRepair: RouteRepair | null } {
  if (!repaired) return { waypoints: state.waypoints, routeRepair: state.routeRepair };
  return {
    waypoints: repairedWaypoints(repaired),
    routeRepair: { original: state.waypoints, changes: repaired.changes },
  };
}

export function planReducer(state: PlanState, action: PlanAction): PlanState {
  switch (action.type) {
    case "WAYPOINT_APPENDED":
      return routeEdited(state, [...state.waypoints, [action.lat, action.lon]]);

    case "WAYPOINT_MOVED":
      return routeEdited(
        state,
        state.waypoints.map((wp, i): [number, number] =>
          i === action.index ? [action.lat, action.lon] : wp,
        ),
      );

    case "WAYPOINT_INSERTED": {
      const next = [...state.waypoints];
      next.splice(action.afterIndex + 1, 0, [action.lat, action.lon]);
      return routeEdited(state, next);
    }

    case "WAYPOINT_DELETED":
      return routeEdited(
        state,
        state.waypoints.filter((_, i) => i !== action.index),
      );

    case "ARCHETYPE_CHANGED":
      return edited(state, { archetype: action.archetype });

    case "DEPARTURE_CHANGED":
      return edited(state, { departure: action.departure });

    case "TIME_ANCHOR_CHANGED":
      if (action.timeAnchor === state.timeAnchor) return state;
      return edited(state, { timeAnchor: action.timeAnchor });

    case "COMPARE_OPENED":
      // The plan's results stay in memory under the comparison, and the
      // windows stay under the plan when it closes: the render branches gate
      // on `mode`, so nothing stale leaks visually, and toggling back and
      // forth costs no computation.
      return {
        ...state,
        mode: "compare",
        compareAxis: action.axis,
        variant: null,
        actionTaken: true,
        returnTo: null,
        // Each opening starts on the plan's own option and departure.
        pendingTrackId: null,
        pendingWindowAt: null,
        apiError: null,
        retry: null,
        ...(action.sweep
          ? {
              sweepEarliest: action.sweep.earliest,
              sweepLatest: action.sweep.latest,
              sweepIntervalHours: action.sweep.intervalHours,
            }
          : {}),
      };

    case "COMPARE_CLOSED":
      if (state.mode === "single") return state;
      // A variant half drawn goes with the screen it was drawn on: kept, it
      // held the map in drawing mode and hid the settings of the other axis.
      // An option touched and not retained stays out of the plan, and off
      // the map.
      return {
        ...state,
        mode: "single",
        variant: null,
        returnTo: null,
        pendingTrackId: null,
        pendingWindowAt: null,
        highlightedTrackId:
          state.pendingTrackId !== null && state.highlightedTrackId === state.pendingTrackId
            ? null
            : state.highlightedTrackId,
        apiError: null,
        retry: null,
      };

    case "PLAN_KEPT":
      if (state.returnTo === null) return state;
      // Kept from the track axis, the option on screen is the plan and the
      // other options go: reopening the comparison would otherwise list a
      // "plan's track" that is no longer the plan's.
      return state.returnTo === "tracks"
        ? { ...state, returnTo: null, ...NO_TRACKS }
        : { ...state, returnTo: null };

    case "FORM_OPENED":
      return state.actionTaken ? state : { ...state, actionTaken: true };

    case "LINK_SETTINGS_CLEARED": {
      if (state.link === null) return state;
      // The results on screen were computed on the link's settings: stale
      // from now on, like after a change of boat, and the windows of the
      // comparison with them, so it cannot show them as fresh once the plan
      // is recomputed. The address bar drops the two parameters at once,
      // not at the next commit: a reload in between must not bring them back.
      const departure =
        state.passage !== null && !state.isStale
          ? toNaiveLocal(new Date(state.passage.departure_time))
          : state.departure;
      return withPersist(
        edited(state, { link: null, windows: null, metaWarnings: [] }),
        {
          url:
            state.waypoints.length >= 2
              ? buildPlanUrl(state.waypoints, departure, state.archetype, null)
              : "/plan",
        },
      );
    }

    case "VARIANT_STARTED":
      if (state.waypoints.length < 2 || state.tracks.length >= MAX_TRACKS) return state;
      return { ...state, variant: startVariant(state.waypoints), highlightedTrackId: null };

    case "VARIANT_POINT_ADDED":
      if (!state.variant) return state;
      return { ...state, variant: addVariantPoint(state.variant, action.lat, action.lon) };

    case "VARIANT_POINT_MOVED":
      if (!state.variant) return state;
      return {
        ...state,
        variant: state.variant.map((wp, i): [number, number] =>
          i === action.index ? [action.lat, action.lon] : wp,
        ),
      };

    case "VARIANT_POINT_INSERTED": {
      if (!state.variant) return state;
      const next = [...state.variant];
      next.splice(action.afterIndex + 1, 0, [action.lat, action.lon]);
      return { ...state, variant: next };
    }

    case "VARIANT_POINT_DELETED": {
      // The ends are the plan's: a variant keeps them by construction.
      if (!state.variant) return state;
      if (action.index <= 0 || action.index >= state.variant.length - 1) return state;
      return { ...state, variant: state.variant.filter((_, i) => i !== action.index) };
    }

    case "VARIANT_CANCELLED":
      return state.variant === null ? state : { ...state, variant: null };

    case "VARIANT_FINISHED": {
      if (!state.variant || !isVariantComplete(state.variant)) return state;
      // The first variant makes the plan's own track option 1, with the
      // passage it has when it is fresh; the shell computes it otherwise.
      const fresh = !state.isStale && state.passage !== null && state.complexity !== null;
      const base: Track[] =
        state.tracks.length > 0
          ? state.tracks
          : [
              {
                id: PLAN_TRACK_ID,
                waypoints: state.waypoints,
                createdAt: action.createdAt,
                passage: fresh ? state.passage : null,
                complexity: fresh ? state.complexity : null,
                forecastUpdatedAt: fresh ? state.forecastUpdatedAt : null,
                error: null,
              },
            ];
      const track: Track = {
        id: action.id,
        waypoints: state.variant,
        createdAt: action.createdAt,
        passage: null,
        complexity: null,
        forecastUpdatedAt: null,
        error: null,
      };
      return { ...state, tracks: [...base, track], variant: null, highlightedTrackId: action.id };
    }

    case "TRACK_STARTED":
      return {
        ...state,
        tracksStale: false,
        tracks: state.tracks.map((t) => (t.id === action.trackId ? { ...t, error: null } : t)),
        trackRequests: {
          ...state.trackRequests,
          [action.trackId]: { id: action.requestId, editSeq: state.editSeq },
        },
      };

    case "TRACK_COMPUTED":
    case "TRACK_FAILED": {
      const request = state.trackRequests[action.trackId];
      if (!request || request.id !== action.requestId) return state;
      const rest = { ...state.trackRequests };
      delete rest[action.trackId];
      // Edited mid-flight: the answer is about a departure or a boat the
      // reader has left behind. `tracksStale` already says so.
      if (request.editSeq !== state.editSeq) return { ...state, trackRequests: rest };
      const next: PlanState = {
        ...state,
        trackRequests: rest,
        tracks: state.tracks.map((t) =>
          t.id !== action.trackId
            ? t
            : action.type === "TRACK_COMPUTED"
              ? {
                  ...t,
                  passage: action.passage,
                  complexity: action.complexity,
                  forecastUpdatedAt: action.forecastUpdatedAt,
                  error: null,
                  // The option becomes the route the server planned.
                  ...(action.repairedRoute
                    ? {
                        waypoints: repairedWaypoints(action.repairedRoute),
                        repair: { original: t.waypoints, changes: action.repairedRoute.changes },
                      }
                    : {}),
                }
              : { ...t, error: action.error },
        ),
      };
      // The plan's own route, computed here first (a link opened on the
      // comparison, a variant drawn over a stale plan): this is the plan's
      // passage too, on the route it was planned on, repair included.
      const own = state.tracks.find((t) => t.id === action.trackId);
      if (
        action.type === "TRACK_FAILED" ||
        !own ||
        !waypointsEqual(own.waypoints, state.waypoints) ||
        state.pending !== null ||
        (state.passage !== null && !state.isStale)
      ) {
        return next;
      }
      const { waypoints, routeRepair } = plannedRoute(state, action.repairedRoute);
      const departure = toNaiveLocal(new Date(action.passage.departure_time));
      return withPersist(
        {
          ...next,
          waypoints,
          routeRepair,
          originWaypoints: waypoints,
          passage: action.passage,
          complexity: action.complexity,
          forecastUpdatedAt: action.forecastUpdatedAt,
          isStale: false,
        },
        {
          url: buildPlanUrl(waypoints, departure, state.archetype, state.link),
          cache: {
            kind: "single",
            waypoints,
            archetype: state.archetype,
            configFingerprint: action.configFingerprint,
            departure,
            passage: action.passage,
            complexity: action.complexity,
            forecastUpdatedAt: action.forecastUpdatedAt,
          },
        },
      );
    }

    case "TRACK_OPENED": {
      const track = state.tracks.find((t) => t.id === action.id);
      if (!track || !track.passage || !track.complexity) return state;
      const resolved = toNaiveLocal(new Date(track.passage.departure_time));
      return withPersist(
        {
          ...state,
          mode: "single",
          variant: null,
          waypoints: track.waypoints,
          originWaypoints: track.waypoints,
          routeRepair: track.repair ?? null,
          repairDeclined: false,
          passage: track.passage,
          complexity: track.complexity,
          forecastUpdatedAt: track.forecastUpdatedAt,
          isStale: false,
          selectedLegIdx: null,
          selectedStepIdx: null,
          returnTo: "tracks",
          openedTrackId: track.id,
          apiError: null,
          retry: null,
          pending: null,
        },
        {
          url: buildPlanUrl(track.waypoints, resolved, state.archetype, state.link),
          cache: {
            kind: "single",
            waypoints: track.waypoints,
            archetype: state.archetype,
            configFingerprint: action.configFingerprint,
            departure: resolved,
            passage: track.passage,
            complexity: track.complexity,
            forecastUpdatedAt: track.forecastUpdatedAt ?? "",
          },
        },
      );
    }

    case "TRACK_SELECTED": {
      const track = state.tracks.find((t) => t.id === action.id);
      if (!track || !track.passage || !track.complexity || state.tracksStale) return state;
      if (waypointsEqual(track.waypoints, state.waypoints)) return state;
      const resolved = toNaiveLocal(new Date(track.passage.departure_time));
      return withPersist(
        {
          ...state,
          waypoints: track.waypoints,
          originWaypoints: track.waypoints,
          routeRepair: track.repair ?? null,
          repairDeclined: false,
          passage: track.passage,
          complexity: track.complexity,
          forecastUpdatedAt: track.forecastUpdatedAt,
          isStale: false,
          selectedLegIdx: null,
          selectedStepIdx: null,
          // Retained: nothing is waiting any more.
          pendingTrackId: null,
          // The sweep was run on the route just left: the departure axis
          // computes again on this one when it is next shown.
          windows: null,
          metaWarnings: [],
          apiError: null,
          retry: null,
        },
        {
          url: buildPlanUrl(track.waypoints, resolved, state.archetype, state.link),
          cache: {
            kind: "single",
            waypoints: track.waypoints,
            archetype: state.archetype,
            configFingerprint: action.configFingerprint,
            departure: resolved,
            passage: track.passage,
            complexity: track.complexity,
            forecastUpdatedAt: track.forecastUpdatedAt ?? "",
          },
        },
      );
    }

    case "TRACK_REMOVED": {
      const removed = state.tracks.find((t) => t.id === action.id);
      if (!removed) return state;
      // The option the plan is on stays: choose another one first. The
      // plan's own track goes like any other once the plan is elsewhere.
      if (waypointsEqual(removed.waypoints, state.waypoints)) return state;
      const rest = state.tracks.filter((t) => t.id !== action.id);
      const requests = { ...state.trackRequests };
      delete requests[action.id];
      return {
        ...state,
        // A single option left is the plan's route: the axis is the plan alone.
        tracks: rest.length > 1 ? rest : [],
        trackRequests: requests,
        highlightedTrackId: state.highlightedTrackId === action.id ? null : state.highlightedTrackId,
        pendingTrackId: state.pendingTrackId === action.id ? null : state.pendingTrackId,
        openedTrackId: state.openedTrackId === action.id ? null : state.openedTrackId,
        returnTo: state.openedTrackId === action.id ? null : state.returnTo,
      };
    }

    case "TRACK_PENDING": {
      // The plan's own option is no pending choice: touching it again goes
      // back to the plan as it is.
      const planId = state.tracks.find((t) => waypointsEqual(t.waypoints, state.waypoints))?.id ?? null;
      const touched = action.id !== null && state.tracks.some((t) => t.id === action.id) ? action.id : null;
      const pending = touched === planId ? null : touched;
      // Drawn full on the map, the others thin: the touched option, or the
      // plan's when nothing waits.
      return { ...state, pendingTrackId: pending, highlightedTrackId: pending ?? planId };
    }

    case "WINDOW_PENDING": {
      const touched = action.at === null ? undefined : (state.windows ?? []).find((w) => w.departure === action.at);
      const at = touched && !isPlanDeparture(touched, state.departure) ? touched.departure : null;
      return at === state.pendingWindowAt ? state : { ...state, pendingWindowAt: at };
    }

    case "TRACK_HIGHLIGHTED":
      return state.highlightedTrackId === action.id ? state : { ...state, highlightedTrackId: action.id };

    case "SWEEP_CHANGED":
      // Moving the sweep range does not invalidate anything: no `editSeq`
      // bump, no staleness. The user is filling in a form, not editing a
      // computed plan.
      return {
        ...state,
        sweepEarliest: action.earliest ?? state.sweepEarliest,
        sweepLatest: action.latest ?? state.sweepLatest,
        sweepIntervalHours: action.intervalHours ?? state.sweepIntervalHours,
      };

    case "LEG_SELECTED":
      return { ...state, selectedLegIdx: action.index, selectedStepIdx: null };

    case "STEP_SELECTED":
      // A step without an open leg is meaningless: nothing to attach it to.
      if (state.selectedLegIdx === null) return state;
      return { ...state, selectedStepIdx: action.index };

    case "FETCH_STARTED":
      return {
        ...state,
        // Asking for a computation is the one gesture the compact step of
        // the mobile panel waits for.
        actionTaken: true,
        apiError: null, retry: null,
        pending: { id: action.requestId, kind: action.kind, editSeq: state.editSeq, actionTaken: state.actionTaken },
      };

    case "FETCH_SUCCEEDED": {
      const applies = verdict(state, action.requestId);
      if (applies === "superseded") return state;
      if (applies === "outdated") {
        // Edited mid-flight: the answer describes a plan the user has left
        // behind. Drop it whole rather than showing it as fresh or persisting
        // it next to the new waypoints. `isStale` is already true.
        return { ...state, pending: null };
      }
      if (action.kind === "single") {
        // The URL and the cache always carry the *resolved* departure: in
        // arrival mode what the user typed is a target ETA, and persisting it
        // would break reload. The slider keeps showing what they typed.
        const resolved = toNaiveLocal(new Date(action.passage.departure_time));
        // A route the server repaired is the route on screen from now on:
        // drawn, editable, in the address bar and in the cache.
        const { waypoints, routeRepair } = plannedRoute(state, action.repairedRoute);
        return withPersist(
          {
            ...state,
            waypoints,
            routeRepair,
            pending: null,
            isStale: false,
            selectedLegIdx: null,
            selectedStepIdx: null,
            // A computed route is the one the next edits will be edits of.
            originWaypoints: waypoints,
            passage: action.passage,
            complexity: action.complexity,
            forecastUpdatedAt: action.forecastUpdatedAt,
          },
          {
            url: buildPlanUrl(waypoints, resolved, state.archetype, state.link),
            cache: {
              kind: "single",
              waypoints,
              archetype: state.archetype,
              configFingerprint: action.configFingerprint,
              departure: resolved,
              passage: action.passage,
              complexity: action.complexity,
              forecastUpdatedAt: action.forecastUpdatedAt,
            },
          },
        );
      }
      // Sweep. Single-mode results are deliberately left alone: the render
      // branches gate on `mode`, unless they are not about the plan that was
      // swept: none yet (a link opened on the comparison), an edited plan, or
      // a repaired route, which then is the plan's route too. The sweep has
      // the plan's own departure among its slots most of the time, and lends
      // it its passage.
      const swept = plannedRoute(state, action.repairedRoute);
      const outdatedPlan = state.isStale || action.repairedRoute !== undefined;
      const kept =
        !outdatedPlan && state.passage !== null && state.complexity !== null
          ? { passage: state.passage, complexity: state.complexity }
          : null;
      // An arrival is no departure to look up.
      const lent =
        kept === null && state.timeAnchor === "departure"
          ? passageAt(action.windows, state.departure)
          : null;
      const plan = kept ?? lent;
      return withPersist(
        {
          ...state,
          waypoints: swept.waypoints,
          routeRepair: swept.routeRepair,
          pending: null,
          isStale: false,
          originWaypoints: swept.waypoints,
          passage: plan?.passage ?? null,
          complexity: plan?.complexity ?? null,
          windows: action.windows,
          // New slots: the one touched among the old ones is gone.
          pendingWindowAt: null,
          metaWarnings: action.metaWarnings,
          windowsUpdatedAt: action.forecastUpdatedAt,
          forecastUpdatedAt: kept ? state.forecastUpdatedAt : lent ? action.forecastUpdatedAt : null,
        },
        {
          ...(outdatedPlan
            ? { url: buildPlanUrl(swept.waypoints, state.departure, state.archetype, state.link) }
            : {}),
          cache: {
            kind: "compare",
            waypoints: swept.waypoints,
            archetype: state.archetype,
            configFingerprint: action.configFingerprint,
            sweepEarliest: state.sweepEarliest,
            sweepLatest: state.sweepLatest,
            sweepIntervalHours: state.sweepIntervalHours,
            windows: action.windows,
            metaWarnings: action.metaWarnings,
            forecastUpdatedAt: action.forecastUpdatedAt,
            ...(lent
              ? { plan: { ...lent, departure: state.departure, forecastUpdatedAt: action.forecastUpdatedAt } }
              : {}),
          },
        },
      );
    }

    case "ROUTE_REPAIR_REVERTED":
      if (state.routeRepair === null) return state;
      return {
        ...routeEdited(state, state.routeRepair.original),
        repairDeclined: true,
      };

    case "FETCH_FAILED": {
      const applies = verdict(state, action.requestId);
      if (applies === "superseded") return state;
      // Same rule as a success: an error about a plan the user has already
      // moved on from is noise, not information.
      if (applies === "outdated") return { ...state, pending: null };
      return { ...state, pending: null, apiError: action.error, retry: null };
    }

    case "FETCH_OFFLINE": {
      const applies = verdict(state, action.requestId);
      if (applies === "superseded") return state;
      if (applies === "outdated") return { ...state, pending: null };
      const actionTaken = state.pending?.actionTaken ?? state.actionTaken;
      return { ...state, pending: null, apiError: null, retry: null, actionTaken };
    }

    case "FETCH_RETRY_SCHEDULED": {
      // Same gate as a failure: a wait about a plan the reader has moved on
      // from is not worth showing. The hook still fires the retry, which
      // computes the plan as it stands then.
      const applies = verdict(state, action.requestId);
      if (applies === "superseded") return state;
      if (applies === "outdated") return { ...state, pending: null };
      return {
        ...state,
        pending: null,
        apiError: null,
        retry: { at: action.at, attempt: action.attempt, max: action.max },
      };
    }

    case "WINDOW_SELECTED": {
      const base: PlanState = {
        ...state,
        mode: "single",
        variant: null,
        departure: action.departure,
        // The slot is the plan's now: nothing waits any more.
        pendingWindowAt: null,
        // The comparison stays open behind the plan: the map offers the way
        // back to it until this slot is kept or the route edited.
        returnTo: "slots",
        // The options were computed on the departure just left; the shell
        // recomputes them on this one.
        tracksStale: state.tracks.length > 0 ? true : state.tracksStale,
        metaWarnings: [],
        apiError: null, retry: null,
      };
      if (!action.window.passage || !action.window.complexity_full) {
        // Older deployments answer the sweep without the per-window detail.
        // The shell computes instead; the table goes away so the two views
        // cannot disagree while it does.
        // The plan too: the passage in hand left at another time.
        return { ...base, windows: null, passage: null, complexity: null, forecastUpdatedAt: null };
      }
      // Windows are kept so toggling back to compare shows the table again
      // with no refetch.
      return withPersist(
        {
          ...base,
          pending: null,
          isStale: false,
          selectedLegIdx: null,
          selectedStepIdx: null,
          originWaypoints: state.waypoints,
          passage: action.window.passage,
          complexity: action.window.complexity_full,
          forecastUpdatedAt: state.windowsUpdatedAt,
        },
        {
          url: buildPlanUrl(state.waypoints, action.departure, state.archetype, state.link),
          cache: {
            kind: "single",
            waypoints: state.waypoints,
            archetype: state.archetype,
            configFingerprint: action.configFingerprint,
            departure: action.departure,
            passage: action.window.passage,
            complexity: action.window.complexity_full,
            forecastUpdatedAt: state.windowsUpdatedAt ?? "",
            inheritFingerprint: true,
          },
        },
      );
    }

    case "RESET":
      return withPersist(
        {
          ...state,
          waypoints: [],
          originWaypoints: [],
          archetype: action.archetype,
          departure: action.departure,
          timeAnchor: "departure",
          mode: "single",
          compareAxis: "slots",
          sweepEarliest: action.departure,
          sweepLatest: action.sweepLatest,
          sweepIntervalHours: 3,
          // A new plan is the reader's own: the link spoke for the one discarded.
          link: null,
          routeRepair: null,
          repairDeclined: false,
          passage: null,
          complexity: null,
          windows: null,
          metaWarnings: [],
          forecastUpdatedAt: null,
          windowsUpdatedAt: null,
          selectedLegIdx: null,
          selectedStepIdx: null,
          actionTaken: false,
          returnTo: null,
          pendingWindowAt: null,
          ...NO_TRACKS,
          isStale: false,
          apiError: null, retry: null,
          // Anything in flight stops counting: its reply will be dropped by
          // `isCurrent`, and the shell aborts it anyway.
          pending: null,
          editSeq: state.editSeq + 1,
        },
        { url: "/plan", cache: { kind: "clear" } },
      );

    case "PLAN_RESTORED": {
      const s = action.snapshot;
      // Nothing of the snapshot's transport survives: whatever was in flight
      // when the plan was cleared was aborted with it, and a reply still on
      // its way is dropped by the bumped `editSeq`.
      const restored: PlanState = {
        ...s,
        pending: null,
        trackRequests: {},
        retry: null,
        editSeq: state.editSeq + 1,
        persist: null,
        persistSeq: state.persistSeq,
      };
      // The address bar and the cache go back to the last computed plan, the
      // one the reset cleared: its route is `originWaypoints`, which a later
      // edit (a stale plan) leaves behind. The draft follows the state.
      if (!s.passage || !s.complexity) return restored;
      const resolved = toNaiveLocal(new Date(s.passage.departure_time));
      return withPersist(restored, {
        url: buildPlanUrl(s.originWaypoints, resolved, s.archetype, s.link),
        cache: {
          kind: "single",
          waypoints: s.originWaypoints,
          archetype: s.archetype,
          configFingerprint: action.configFingerprint,
          departure: resolved,
          passage: s.passage,
          complexity: s.complexity,
          forecastUpdatedAt: s.forecastUpdatedAt ?? "",
        },
      });
    }
  }
}

// ── selectors ────────────────────────────────────────────────────────────────

/** The comparison on screen, as the address says it, so that reloading or
    sharing it gives the same screen. Null on the plan, and while the plan is
    edited: the address still names the route last computed, and the edits are
    the draft's to bring back. */
export function comparisonOnScreen(state: PlanState): PlanCompare | null {
  if (state.mode !== "compare" || state.isStale) return null;
  if (state.compareAxis === "slots") {
    return {
      axis: "slots",
      sweep: {
        earliest: state.sweepEarliest,
        latest: state.sweepLatest,
        intervalHours: state.sweepIntervalHours,
      },
    };
  }
  const own = state.tracks.find((t) => waypointsEqual(t.waypoints, state.waypoints));
  const alternatives = state.tracks
    .filter((t) => t !== own)
    .map(({ waypoints, name }) => ({ waypoints, name }));
  return alternatives.length > 0 ? { axis: "tracks", name: own?.name, alternatives } : null;
}

/** Per-kind spinners. One shared flag used to blank the panel during a sweep
    even when the user was looking at the single-mode view. */
export function isFetching(state: PlanState, kind: FetchKind): boolean {
  return state.pending?.kind === kind;
}

/** The plan is stale because its route moved: the points on the map are no
    longer the route last computed. A change of departure or of boat leaves
    the route as computed, so the plan is stale without being this; a route
    put back point for point (the undo of a removed point) is not this
    either. No state of its own: the route last computed is
    `originWaypoints` already. On a phone the drawer folds to the « La route
    a changé » banner while this holds (`PlanPage`). */
export function isRouteStale(state: PlanState): boolean {
  return state.isStale && !waypointsEqual(state.waypoints, state.originWaypoints);
}

/** What the panel currently shows as loading: the computation that belongs to
    the mode on screen, never the other one. */
export function isLoadingForMode(state: PlanState): boolean {
  if (state.mode !== "compare") return isFetching(state, "single");
  // The track axis shows each option computing on its own row.
  return state.compareAxis === "slots" && isFetching(state, "sweep");
}
