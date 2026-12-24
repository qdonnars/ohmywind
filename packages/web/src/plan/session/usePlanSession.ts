// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

/**
 * The imperative shell around `plan/session/reducer.ts`.
 *
 * Everything that touches the outside world lives here: the two computations,
 * their abort controllers, the `/config` preferences read at request time, and
 * the single effect that writes to the address bar, to the simulation cache
 * and to this tab's draft. The reducer stays pure and testable without a DOM.
 *
 * Request lifecycle:
 *
 * 1. a monotonic id is minted and handed to `FETCH_STARTED`;
 * 2. any request still in flight is aborted, so at most one computation is
 *    ever pending and the browser stops paying for the one nobody wants;
 * 3. the reply is dispatched with its id. The reducer drops it when a newer
 *    request has replaced it, or when the user edited the plan meanwhile.
 *
 * The abort covers the POST to the API. Sampling the forecast corridor
 * (`buildForecastCacheSafe`) is not interruptible yet, so an aborted
 * computation may still finish gathering data it will not use; the reply is
 * dropped either way.
 */

import { useCallback, useEffect, useLayoutEffect, useMemo, useReducer, useRef } from "react";
import {
  fetchPassage,
  fetchPassageByEta,
  fetchPassageWindows,
  coldStartDelay,
  friendlyError,
  type PlanOverrides,
} from "../../api/passage";
import {
  buildForecastCacheSafe,
  singleWindowMs,
  sweepWindowMs,
  etaWindowMs,
} from "../../api/forecastCache";
import { activeModels, loadModelConfig } from "../../config/modelConfig";
import {
  BASE_POLARS,
  defaultPolarConfig,
  effectivePolar,
  isPersoActive,
  isPolarCustomized,
  loadPolarConfig,
  planEfficiency,
  polarFingerprint,
  savePolarConfig,
  type PolarConfig,
} from "../../config/polarConfig";
import { withCompare, type LinkSettings } from "../parseUrl";
import { toTzAware } from "../../domain/datetime";
import type { PassageWindow } from "../types";
import type { TimeAnchor } from "../ModeToggle";
import { defaultSweep, type CompareAxis, type SweepParams } from "../compare/slots";
import { isVariantComplete, PLAN_TRACK_ID } from "../compare/tracks";
import { SERVER_TIMEOUT_MS, withDeadline } from "../../api/deadline";
import { prepareRoute } from "../repair/client";
import { noteIfOffline } from "../../offline/offlineNotice";
import { t } from "../../i18n";
import {
  comparisonOnScreen,
  createInitialState,
  planReducer,
  isFetching,
  isLoadingForMode,
  type PlanState,
} from "./reducer";
import type { InitialSession } from "./initial";
import { defaultSweepLatest, tomorrowRoundedLocal } from "./initial";
import { toNaiveLocal } from "../../domain/datetime";
import { applyCacheCommand, applyUrlWrite, resyncUrl, syncDraft } from "./persist";
import { notePlanComputed } from "../../native/reviewPrompt";

// Build the plan-time overrides payload from current /config preferences.
// Read at request time (not at mount) so a /config tweak takes effect on the
// next refetch without a page reload. Polar matrix is only attached when the
// editor deviates from the default for the active archetype. Otherwise the
// server's bundled polar wins, saving ~kB per request.
//
// A link that carries an engine (#534) wins over the /config one for this
// plan. The API only takes the engine inside the polar payload, so with no
// perso polar active the bundled polar of the requested boat travels, as the
// server has it, with the link's engine on it. `polarCfg` is a parameter for
// the tests; nothing here writes it back.
export function resolveOverrides(
  link: LinkSettings | null,
  archetype: string,
  polarCfg: PolarConfig = loadPolarConfig(),
): PlanOverrides {
  const overrides: PlanOverrides = {};
  const modelCfg = loadModelConfig();
  const models = activeModels(modelCfg);
  if (models.length > 0) overrides.models = models;
  const motor = link?.motor ?? null;
  const withLinkMotor = (polar: PlanOverrides["polar"]) =>
    polar && motor
      ? { ...polar, motor_threshold_kn: motor.thresholdKn, motor_speed_kn: motor.speedKn }
      : polar;
  if (!isPersoActive(polarCfg)) {
    if (motor && archetype in BASE_POLARS) {
      overrides.polar = withLinkMotor(effectivePolar(defaultPolarConfig(), archetype));
    }
    return overrides;
  }
  // The custom matrix is always built on cfg.base's grid, the boat of record
  // while the perso polar is the active pick (#220). The page's slug matches
  // it (seeded via initialPlanBoat, re-pinned by selectPerso), so passing it
  // here would be redundant at best and, in a cross-tab /config edit, would
  // resurrect the mismatch. When perso is parked in favour of a stock
  // archetype, no matrix travels unless the link brings an engine (above):
  // the server's bundled polar for the requested slug wins.
  overrides.polar = withLinkMotor(effectivePolar(polarCfg));
  return overrides;
}

// Plan-time efficiency: the link's when it carries one, else the /config
// performance coefficient, always explicit since config v3 (1.0 = race trim,
// 0.75 = typical cruising).
export function resolveEfficiency(
  link: LinkSettings | null,
  polarCfg: PolarConfig = loadPolarConfig(),
): number {
  return link?.efficiency ?? planEfficiency(polarCfg);
}

// Joint fingerprint of model + polar config. Same shape across single &
// compare so the cache check is a one-liner. Read at the same moment as the
// result lands, so the persisted simulation is paired with the config that
// produced it.
/** Automatic attempts after a cold-start failure, before the error shows. */
const MAX_COLD_START_RETRIES = 4;

export function currentConfigFingerprint(link: LinkSettings | null = null): string {
  const base = `${activeModels(loadModelConfig()).join(",")}|${polarFingerprint(loadPolarConfig())}`;
  // A plan computed on a link's settings is not one computed on /config's:
  // neither may be restored for the other from the last-simulation cache. The
  // night is no part of it: it changes what is said, not what is computed.
  if (!link || (link.motor === null && link.efficiency === null)) return base;
  const motor = link.motor ? `${link.motor.thresholdKn}/${link.motor.speedKn}` : "";
  return `${base}|link:m${motor}|e${link.efficiency ?? ""}`;
}

/**
 * One passage, from the route on the map to the server's answer: the one path
 * the plan and each option of the track axis go through.
 *
 * The settings are read here, before anything is asked, so that the
 * fingerprint persisted with the result is that of the settings it was
 * computed on.
 *
 * The route corridor is sampled in the browser and attached so the server
 * reads weather from this payload instead of calling Open-Meteo itself
 * (distributes the upstream load off the Space's single IP). On any failure
 * the cache is undefined and the server fetches live. A route over land is
 * repaired here first (see `prepareRoute`); the corridor is then sampled
 * along the route that will be planned. Each step has its own limit; the
 * server's starts when it is asked, and leaves it the time to wake up.
 */
async function computePassage(ask: {
  waypoints: [number, number][];
  archetype: string;
  departure: string;
  anchor: TimeAnchor;
  link: LinkSettings | null;
  /** Whether a route over land may be repaired (here, in the browser). */
  repair: boolean;
  signal: AbortSignal;
}) {
  const { archetype, anchor, link } = ask;
  const overrides = resolveOverrides(link, archetype);
  const efficiency = resolveEfficiency(link);
  const configFingerprint = currentConfigFingerprint(link);
  const departureIso = toTzAware(ask.departure);
  const anchorMs = Date.parse(departureIso);
  const route = await prepareRoute(ask.waypoints, ask.repair);
  const window =
    anchor === "arrival"
      ? etaWindowMs(route.waypoints, anchorMs)
      : singleWindowMs(route.waypoints, anchorMs);
  const forecastCache = await buildForecastCacheSafe(route.waypoints, { window });
  const res = await withDeadline(SERVER_TIMEOUT_MS, ask.signal, (signal) => {
    const params = { waypoints: route.waypoints, archetype, efficiency, overrides, forecastCache, signal };
    return anchor === "arrival"
      ? fetchPassageByEta({ ...params, targetArrival: departureIso })
      : fetchPassage({ ...params, departure: departureIso });
  });
  return {
    configFingerprint,
    passage: res.passage,
    complexity: res.complexity,
    forecastUpdatedAt: res.forecast_updated_at,
    repairedRoute: route.repaired,
  };
}

/** Everything `/plan` can do, as named intents rather than setters. */
export interface PlanActions {
  appendWaypoint: (lat: number, lon: number) => void;
  moveWaypoint: (index: number, lat: number, lon: number) => void;
  insertWaypoint: (afterIndex: number, lat: number, lon: number) => void;
  deleteWaypoint: (index: number) => void;
  setArchetype: (slug: string) => void;
  selectPerso: () => void;
  setDeparture: (value: string) => void;
  setTimeAnchor: (anchor: TimeAnchor) => void;
  /** Mobile: leave the compact step for the form, without computing. */
  openForm: () => void;
  /** « Revenir à mes réglages »: drop the link's engine and efficiency and
      recompute the plan on /config's, when it had a result. */
  clearLinkSettings: () => void;
  /** « Revenir à mon tracé »: the route as drawn comes back, and is computed
      as drawn, never repaired, until it is edited. */
  revertRouteRepair: () => void;
  /** The door in the plan. On the departure axis, a comparison that has no
      fresh windows to show is seeded on the plan's departure and computed
      at once, so opening it is an answer rather than a form. */
  openCompare: (axis?: CompareAxis) => void;
  /** « ‹ Plan »: back to the plan, the windows kept for the next time. */
  closeCompare: () => void;
  /** « Garder » on the return banner. */
  keepPlan: () => void;
  /** « Appliquer » in the window settings: the sweep is set and recomputed
      in one go, so the list never shows a window it was not computed for. */
  applySweep: (sweep: SweepParams) => void;
  // ── the track axis ────────────────────────────────────────────────────────
  /** « Tracer une variante »: the map draws a new track between the plan's ends. */
  startVariant: () => void;
  addVariantPoint: (lat: number, lon: number) => void;
  moveVariantPoint: (index: number, lat: number, lon: number) => void;
  insertVariantPoint: (afterIndex: number, lat: number, lon: number) => void;
  deleteVariantPoint: (index: number) => void;
  cancelVariant: () => void;
  /** « Terminer et comparer »: the variant becomes an option and is computed
      with the plan's departure, the plan's own track too when it has no
      fresh passage to lend. */
  finishVariant: () => void;
  /** Recompute every option on the departure and the boat as they stand. */
  computeTracks: () => void;
  /** One option again, after it failed. */
  computeTrack: (id: string) => void;
  /** The last computation again (a passage, or the departures), on the plan
      as it stands: the « Réessayer » of a failure. */
  rerun: () => void;
  openTrack: (id: string) => void;
  /** The option becomes the plan's route without leaving the comparison. */
  selectTrack: (id: string) => void;
  removeTrack: (id: string) => void;
  highlightTrack: (id: string | null) => void;
  /** On a phone, an option touched in the list: shown on the map, retained
      only by « Retenir » (`selectTrack`). */
  pickTrack: (id: string | null) => void;
  /** On a phone, a slot touched in the list, by its departure: shown,
      retained only by « Retenir » (`selectWindow`, then `keepPlan`). */
  pickWindow: (at: string | null) => void;
  /** The frozen departure of the track axis: set it and recompute the plan
      and every option on it. */
  applyTrackDeparture: (departure: string) => void;
  selectLeg: (index: number | null) => void;
  /** Open one step of the expanded leg in the card, null for its average. */
  selectStep: (index: number | null) => void;
  /** Compute the single passage for the plan on screen. */
  compute: () => void;
  /** Compute the sweep for the plan on screen. */
  computeWindows: () => void;
  selectWindow: (window: PassageWindow) => void;
  reset: () => void;
  /** « Annuler » after « Nouvel itinéraire »: the plan read just before the
      reset comes back as it was. */
  restorePlan: (snapshot: PlanState) => void;
}

export interface PlanSession {
  state: PlanState;
  actions: PlanActions;
  /** Spinner of the view on screen: never the other mode's computation. */
  isLoading: boolean;
  isLoadingSingle: boolean;
  isLoadingSweep: boolean;
}

export function usePlanSession(initial: InitialSession): PlanSession {
  const [state, dispatch] = useReducer(planReducer, initial, createInitialState);

  // Mutable because they belong to the transport, not to the rendered state.
  const requestIdRef = useRef(0);
  const abortRef = useRef<AbortController | null>(null);
  // Latest state, so the one-shot actions (compute, drill-down, reset) can
  // read the current plan without listing every field in their dependency
  // array, which would rebuild every handler on each tick of the departure
  // slider. Refreshed from an effect, never during render: by the time any
  // user gesture can fire, effects have flushed. Route edits deliberately do
  // NOT go through it, they are expressed as actions the reducer applies to
  // its own state, so two clicks in the same frame cannot lose one.
  const stateRef = useRef(state);
  useEffect(() => {
    stateRef.current = state;
  });

  // Cold start. The backend answers "unavailable, retry in N s" while the
  // Space wakes up, which takes it a minute or two. Rather than an error the
  // reader has to read and relaunch by hand, the same request goes again by
  // itself, a few times, with the panel saying so (PlanSidebar). The counter
  // resets on a success and on a request the reader starts; the timer dies
  // with any new request and with the page.
  const retryTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const retryAttemptRef = useRef(0);
  const lastKindRef = useRef<"single" | "sweep">("single");
  const rerunRef = useRef<() => void>(() => {});
  const clearRetryTimer = useCallback(() => {
    if (retryTimerRef.current !== null) {
      clearTimeout(retryTimerRef.current);
      retryTimerRef.current = null;
    }
  }, []);

  /** Mint a request, cancelling whatever was in flight. */
  const startRequest = useCallback((kind: "single" | "sweep") => {
    clearRetryTimer();
    lastKindRef.current = kind;
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    const requestId = requestIdRef.current + 1;
    requestIdRef.current = requestId;
    dispatch({ type: "FETCH_STARTED", requestId, kind });
    return { requestId, signal: controller.signal };
  }, [clearRetryTimer]);

  const onFailure = useCallback((requestId: number, error: unknown) => {
    // An abort is not a failure: the request was replaced or the page left.
    if (error instanceof DOMException && error.name === "AbortError") return;
    // No network at all: not an error of the server. The toast says it in
    // passing, and the panel goes back to its button, for the reader to ask
    // again once the network is back, without reloading.
    if (noteIfOffline()) {
      dispatch({ type: "FETCH_OFFLINE", requestId });
      return;
    }
    // An ApiError carries the server's stable code; anything else only has
    // words, and `friendlyError` falls back to matching them.
    const reported = error instanceof Error ? error : String(error);
    const delay = coldStartDelay(error);
    if (delay !== null && retryAttemptRef.current < MAX_COLD_START_RETRIES) {
      const attempt = retryAttemptRef.current + 1;
      retryAttemptRef.current = attempt;
      dispatch({
        type: "FETCH_RETRY_SCHEDULED",
        requestId,
        at: Date.now() + delay * 1000,
        attempt,
        max: MAX_COLD_START_RETRIES,
      });
      retryTimerRef.current = setTimeout(() => {
        retryTimerRef.current = null;
        rerunRef.current();
      }, delay * 1000);
      return;
    }
    dispatch({ type: "FETCH_FAILED", requestId, error: friendlyError(reported) });
  }, []);

  const runSingle = useCallback(
    (
      waypoints: [number, number][],
      archetype: string,
      departure: string,
      anchor: TimeAnchor = "departure",
      // Read now rather than when the reply lands: the fingerprint persisted
      // with the result has to be that of the settings it was computed on.
      link: LinkSettings | null = stateRef.current.link,
      // Whether a route over land may be repaired (here, in the browser).
      // Passed explicitly by « Revenir à mon tracé », whose state `stateRef`
      // has not caught up with.
      repair: boolean = !stateRef.current.repairDeclined,
    ) => {
      const { requestId, signal } = startRequest("single");
      computePassage({ waypoints, archetype, departure, anchor, link, repair, signal })
        .then((result) => {
          retryAttemptRef.current = 0;
          dispatch({ type: "FETCH_SUCCEEDED", requestId, kind: "single", ...result });
          notePlanComputed();
        })
        .catch((error: unknown) => onFailure(requestId, error));
    },
    [startRequest, onFailure],
  );

  // One controller per option: the options compute side by side, and a
  // redraw of one must not cancel the others. While the backend wakes up each
  // is asked again by itself, like the plan; its row says « computing » all
  // along, so nothing else has to show the wait.
  const trackAbortRef = useRef(new Map<string, AbortController>());
  const trackTimersRef = useRef(new Map<string, ReturnType<typeof setTimeout>>());
  const stopTrack = useCallback((id: string) => {
    trackAbortRef.current.get(id)?.abort();
    trackAbortRef.current.delete(id);
    clearTimeout(trackTimersRef.current.get(id));
    trackTimersRef.current.delete(id);
  }, []);
  const stopTracks = useCallback(() => {
    for (const id of [...trackAbortRef.current.keys()]) stopTrack(id);
  }, [stopTrack]);
  const rerunTrackRef = useRef<(id: string, attempt: number) => void>(() => {});
  const runTrack = useCallback(
    (track: { id: string; waypoints: [number, number][] }, departureOverride?: string, attempt = 0) => {
      const { departure, archetype, timeAnchor, link } = stateRef.current;
      stopTrack(track.id);
      const controller = new AbortController();
      trackAbortRef.current.set(track.id, controller);
      const requestId = requestIdRef.current + 1;
      requestIdRef.current = requestId;
      dispatch({ type: "TRACK_STARTED", trackId: track.id, requestId });
      computePassage({
        waypoints: track.waypoints,
        archetype,
        departure: departureOverride ?? departure,
        anchor: timeAnchor,
        link,
        repair: true,
        signal: controller.signal,
      })
        .then((result) =>
          dispatch({ type: "TRACK_COMPUTED", trackId: track.id, requestId, ...result }),
        )
        .catch((error: unknown) => {
          if (error instanceof DOMException && error.name === "AbortError") return;
          const offline = noteIfOffline();
          const delay = offline ? null : coldStartDelay(error);
          if (delay !== null && attempt < MAX_COLD_START_RETRIES) {
            trackTimersRef.current.set(
              track.id,
              setTimeout(() => rerunTrackRef.current(track.id, attempt + 1), delay * 1000),
            );
            return;
          }
          dispatch({
            type: "TRACK_FAILED",
            trackId: track.id,
            requestId,
            // Without a network the toast says why; the row only says what
            // is missing, next to its « Réessayer ».
            error: offline
              ? t("panel.tracks.row.notComputed")
              : friendlyError(error instanceof Error ? error : String(error)),
          });
        });
    },
    [stopTrack],
  );
  useEffect(() => {
    // On the plan as it stands by then. Edited in between, every option waits
    // for « Recalculer »: asking for this one alone would mix departures.
    rerunTrackRef.current = (id, attempt) => {
      const { tracks, tracksStale } = stateRef.current;
      const track = tracks.find((candidate) => candidate.id === id);
      if (track && !tracksStale) runTrack(track, undefined, attempt);
    };
  }, [runTrack]);

  // `sweep` overrides what the state holds: a caller that has just dispatched
  // new bounds cannot read them back from `stateRef` in the same tick.
  // `route` overrides the state's route and its repair flag, for the same
  // reason as `sweep`: « Revenir à mon tracé » recomputes in the same tick.
  const runSweep = useCallback((
    sweep?: SweepParams,
    route?: { waypoints: [number, number][]; repair: boolean },
  ) => {
    const { archetype, link } = stateRef.current;
    const waypoints = route?.waypoints ?? stateRef.current.waypoints;
    const repair = route?.repair ?? !stateRef.current.repairDeclined;
    const sweepEarliest = sweep?.earliest ?? stateRef.current.sweepEarliest;
    const sweepLatest = sweep?.latest ?? stateRef.current.sweepLatest;
    const sweepIntervalHours = sweep?.intervalHours ?? stateRef.current.sweepIntervalHours;
    const { requestId, signal } = startRequest("sweep");
    const earliestIso = toTzAware(sweepEarliest);
    const latestIso = toTzAware(sweepLatest);
    prepareRoute(waypoints, repair)
      .then(async (route) => {
        const window_ = sweepWindowMs(
          route.waypoints,
          Date.parse(earliestIso),
          Date.parse(latestIso),
        );
        const forecastCache = await buildForecastCacheSafe(route.waypoints, { window: window_ });
        const res = await withDeadline(SERVER_TIMEOUT_MS, signal, (limited) =>
          fetchPassageWindows({
            waypoints: route.waypoints,
            earliest: earliestIso,
            latest: latestIso,
            archetype,
            intervalHours: sweepIntervalHours,
            efficiency: resolveEfficiency(link),
            overrides: resolveOverrides(link, archetype),
            forecastCache,
            signal: limited,
          }),
        );
        retryAttemptRef.current = 0;
        dispatch({
          type: "FETCH_SUCCEEDED",
          requestId,
          kind: "sweep",
          configFingerprint: currentConfigFingerprint(link),
          windows: res.windows,
          metaWarnings: res.meta_notices,
          forecastUpdatedAt: res.forecast_updated_at,
          repairedRoute: route.repaired,
        });
        notePlanComputed();
      })
      .catch((error: unknown) => onFailure(requestId, error));
  }, [startRequest, onFailure]);

  // The retry recomputes the plan as it stands when the timer fires, not as
  // it was when the request failed: an edit in between is not lost, and a
  // route shrunk below two points is not sent.
  useEffect(() => {
    rerunRef.current = () => {
      const s = stateRef.current;
      if (s.waypoints.length < 2) return;
      if (lastKindRef.current === "sweep") runSweep();
      else runSingle(s.waypoints, s.archetype, s.departure, s.timeAnchor);
    };
  }, [runSingle, runSweep]);

  // Leaving the page cancels whatever is in flight, retry timer included.
  useEffect(() => {
    return () => {
      abortRef.current?.abort();
      stopTracks();
      clearRetryTimer();
    };
  }, [clearRetryTimer, stopTracks]);

  // ── the one place this page writes to the outside world ───────────────────
  // One subscription to the state, in two phases. The commands the reducer
  // emits are applied exactly once thanks to their sequence number; the draft
  // continuously mirrors the uncommitted plan.
  //
  // The address bar goes first, during the layout phase, because it shares
  // `window.history` with `useBackDismiss` (see `applyUrlWrite`). Storage
  // waits for the passive pass so a big simulation is never stringified
  // between a commit and its paint.
  //
  // `planUrl` is the address of the plan alone, as last committed, or as the
  // page was opened on until something is. What is written is that address
  // plus the comparison on screen, whichever of the two moved.
  const appliedUrlSeq = useRef(0);
  const planUrl = useRef<string | null>(null);
  const writtenUrl = useRef<string | null>(null);
  useLayoutEffect(() => {
    const opened = window.location.pathname + window.location.search;
    let committed = false;
    const command = state.persist;
    if (command && command.seq > appliedUrlSeq.current) {
      appliedUrlSeq.current = command.seq;
      if (command.url !== undefined) {
        planUrl.current = command.url;
        committed = true;
      }
    }
    planUrl.current ??= opened;
    const url = withCompare(planUrl.current, comparisonOnScreen(state));
    if (committed || url !== (writtenUrl.current ?? opened)) {
      writtenUrl.current = url;
      applyUrlWrite(url);
    }
  }, [state]);

  // A back press that keeps the reader on the page lands on an entry written
  // before the last rewrite; the plan on screen has not moved, so the address
  // bar is put back on it (see `resyncUrl`).
  useEffect(() => {
    const onPopState = () => resyncUrl(writtenUrl.current);
    window.addEventListener("popstate", onPopState);
    return () => window.removeEventListener("popstate", onPopState);
  }, []);

  const appliedCacheSeq = useRef(0);
  useEffect(() => {
    const command = state.persist;
    if (command && command.seq > appliedCacheSeq.current) {
      appliedCacheSeq.current = command.seq;
      applyCacheCommand(command);
    }
    syncDraft(state);
  }, [state]);

  // A link opened on a comparison promised a plan behind it. The comparison
  // usually brings its passage (the slot of the plan's departure, the plan's
  // own option); a departure off the sweep's grid, a failure or a return
  // before the answer leaves none. Once, on the way back to the plan.
  const planOwed = useRef(initial.fromCompareLink && !initial.tracksStale);
  useEffect(() => {
    if (!planOwed.current || state.mode === "compare") return;
    planOwed.current = false;
    const { passage, isStale, pending, waypoints, archetype, departure, timeAnchor } = state;
    if (passage !== null || isStale || pending?.kind === "single" || waypoints.length < 2) return;
    runSingle(waypoints, archetype, departure, timeAnchor);
  }, [state, runSingle]);

  const actions = useMemo<PlanActions>(
    () => ({
      appendWaypoint: (lat, lon) => dispatch({ type: "WAYPOINT_APPENDED", lat, lon }),
      moveWaypoint: (index, lat, lon) =>
        dispatch({ type: "WAYPOINT_MOVED", index, lat, lon }),
      insertWaypoint: (afterIndex, lat, lon) =>
        dispatch({ type: "WAYPOINT_INSERTED", afterIndex, lat, lon }),
      deleteWaypoint: (index) => dispatch({ type: "WAYPOINT_DELETED", index }),
      setArchetype: (slug) => {
        const cfg = loadPolarConfig();
        if (isPolarCustomized(cfg)) {
          // Perso stays defined: picking a stock hull just parks it for
          // planning (no matrix push, the server's bundled polar wins). The
          // tuning is kept untouched so the « Perso » entry brings it back.
          savePolarConfig({ ...cfg, persoActive: false });
        } else {
          // Write through to /config: one boat for the whole app.
          savePolarConfig({ ...cfg, base: slug, source: "archetype" });
        }
        dispatch({ type: "ARCHETYPE_CHANGED", archetype: slug });
      },
      selectPerso: () => {
        // Reactivate the customization and re-pin the page's slug to the grid
        // it was built on.
        const cfg = loadPolarConfig();
        savePolarConfig({ ...cfg, persoActive: true });
        dispatch({ type: "ARCHETYPE_CHANGED", archetype: cfg.base });
      },
      setDeparture: (value) => dispatch({ type: "DEPARTURE_CHANGED", departure: value }),
      setTimeAnchor: (anchor) => dispatch({ type: "TIME_ANCHOR_CHANGED", timeAnchor: anchor }),
      openForm: () => dispatch({ type: "FORM_OPENED" }),
      clearLinkSettings: () => {
        const s = stateRef.current;
        if (s.link === null) return;
        dispatch({ type: "LINK_SETTINGS_CLEARED" });
        // A plan already computed is recomputed at once, so the figures on
        // screen are never the link's under a panel that no longer says so.
        // The settings are passed: `stateRef` only catches up after render.
        if (s.waypoints.length < 2 || s.passage === null) return;
        retryAttemptRef.current = 0;
        runSingle(s.waypoints, s.archetype, s.departure, s.timeAnchor, null);
      },
      revertRouteRepair: () => {
        const s = stateRef.current;
        if (s.routeRepair === null) return;
        const original = s.routeRepair.original;
        dispatch({ type: "ROUTE_REPAIR_REVERTED" });
        retryAttemptRef.current = 0;
        // Recomputed in the view on screen, on the route drawn, as drawn.
        if (s.mode === "compare" && s.compareAxis === "slots") {
          runSweep(undefined, { waypoints: original, repair: false });
        } else {
          runSingle(original, s.archetype, s.departure, s.timeAnchor, s.link, false);
        }
      },
      openCompare: (axis = "slots") => {
        const s = stateRef.current;
        // Windows still describing this route, one at least ahead of us, are
        // shown as they are; a comparison that has none, or whose route
        // moved, starts over from the plan's departure.
        const now = Date.now();
        const fresh =
          !s.isStale && (s.windows ?? []).some((w) => new Date(w.departure).getTime() >= now);
        // Under way, the plan's own departure is history: what is compared
        // starts from the coming hour.
        const from =
          new Date(s.departure).getTime() >= now
            ? s.departure
            : toNaiveLocal(new Date(Math.ceil(now / 3_600_000) * 3_600_000));
        const sweep = axis === "slots" && !fresh ? defaultSweep(from, now) : undefined;
        dispatch({ type: "COMPARE_OPENED", axis, sweep });
        if (sweep && s.waypoints.length >= 2) {
          retryAttemptRef.current = 0;
          runSweep(sweep);
        }
      },
      closeCompare: () => dispatch({ type: "COMPARE_CLOSED" }),
      keepPlan: () => dispatch({ type: "PLAN_KEPT" }),
      applySweep: (sweep) => {
        dispatch({
          type: "SWEEP_CHANGED",
          earliest: sweep.earliest,
          latest: sweep.latest,
          intervalHours: sweep.intervalHours,
        });
        if (stateRef.current.waypoints.length < 2) return;
        retryAttemptRef.current = 0;
        runSweep(sweep);
      },
      startVariant: () => dispatch({ type: "VARIANT_STARTED" }),
      addVariantPoint: (lat, lon) => dispatch({ type: "VARIANT_POINT_ADDED", lat, lon }),
      moveVariantPoint: (index, lat, lon) =>
        dispatch({ type: "VARIANT_POINT_MOVED", index, lat, lon }),
      insertVariantPoint: (afterIndex, lat, lon) =>
        dispatch({ type: "VARIANT_POINT_INSERTED", afterIndex, lat, lon }),
      deleteVariantPoint: (index) => dispatch({ type: "VARIANT_POINT_DELETED", index }),
      cancelVariant: () => dispatch({ type: "VARIANT_CANCELLED" }),
      finishVariant: () => {
        const s = stateRef.current;
        if (!s.variant || !isVariantComplete(s.variant)) return;
        const id = `v${Date.now()}`;
        dispatch({ type: "VARIANT_FINISHED", id, createdAt: toNaiveLocal(new Date()) });
        runTrack({ id, waypoints: s.variant });
        // Read from the snapshot rather than the state the dispatch will
        // produce: same rule as `runSweep`.
        const planLendsPassage = !s.isStale && s.passage !== null && s.complexity !== null;
        if (s.tracks.length === 0 && !planLendsPassage) {
          runTrack({ id: PLAN_TRACK_ID, waypoints: s.waypoints });
        }
      },
      computeTracks: () => {
        for (const track of stateRef.current.tracks) runTrack(track);
      },
      computeTrack: (id) => {
        const track = stateRef.current.tracks.find((candidate) => candidate.id === id);
        if (track) runTrack(track);
      },
      openTrack: (id) =>
        dispatch({
          type: "TRACK_OPENED",
          id,
          configFingerprint: currentConfigFingerprint(stateRef.current.link),
        }),
      selectTrack: (id) =>
        dispatch({
          type: "TRACK_SELECTED",
          id,
          configFingerprint: currentConfigFingerprint(stateRef.current.link),
        }),
      removeTrack: (id) => {
        stopTrack(id);
        dispatch({ type: "TRACK_REMOVED", id });
      },
      highlightTrack: (id) => dispatch({ type: "TRACK_HIGHLIGHTED", id }),
      pickTrack: (id) => dispatch({ type: "TRACK_PENDING", id }),
      pickWindow: (at) => dispatch({ type: "WINDOW_PENDING", at }),
      applyTrackDeparture: (departure) => {
        const s = stateRef.current;
        dispatch({ type: "DEPARTURE_CHANGED", departure });
        if (s.waypoints.length < 2) return;
        retryAttemptRef.current = 0;
        // The plan first, so returning to it finds it fresh, then every
        // option on the same departure.
        runSingle(s.waypoints, s.archetype, departure, s.timeAnchor);
        for (const track of s.tracks) runTrack(track, departure);
      },
      selectLeg: (index) => dispatch({ type: "LEG_SELECTED", index }),
      selectStep: (index) => dispatch({ type: "STEP_SELECTED", index }),
      rerun: () => {
        retryAttemptRef.current = 0;
        rerunRef.current();
      },
      compute: () => {
        retryAttemptRef.current = 0;
        const { waypoints, archetype, departure, timeAnchor } = stateRef.current;
        runSingle(waypoints, archetype, departure, timeAnchor);
      },
      computeWindows: () => {
        retryAttemptRef.current = 0;
        runSweep();
      },
      selectWindow: (window) => {
        const departure = toNaiveLocal(new Date(window.departure));
        dispatch({
          type: "WINDOW_SELECTED",
          window,
          departure,
          configFingerprint: currentConfigFingerprint(stateRef.current.link),
        });
        const s = stateRef.current;
        if (!window.passage || !window.complexity_full) {
          // Backwards-compatible fallback for deployments that answer the
          // sweep without the per-window detail.
          runSingle(s.waypoints, s.archetype, departure);
        }
        // The slot picked is the departure of the track axis too: every
        // option follows it.
        for (const track of s.tracks) runTrack(track, departure);
      },
      reset: () => {
        abortRef.current?.abort();
        stopTracks();
        const departure = tomorrowRoundedLocal(Date.now());
        dispatch({
          type: "RESET",
          archetype: loadPolarConfig().base,
          departure,
          sweepLatest: defaultSweepLatest(departure),
        });
      },
      restorePlan: (snapshot) => {
        abortRef.current?.abort();
        stopTracks();
        clearRetryTimer();
        dispatch({
          type: "PLAN_RESTORED",
          snapshot,
          configFingerprint: currentConfigFingerprint(snapshot.link),
        });
      },
    }),
    [runSingle, runSweep, runTrack, stopTrack, stopTracks, clearRetryTimer],
  );

  return {
    state,
    actions,
    isLoading: isLoadingForMode(state),
    isLoadingSingle: isFetching(state, "single"),
    isLoadingSweep: isFetching(state, "sweep"),
  };
}
