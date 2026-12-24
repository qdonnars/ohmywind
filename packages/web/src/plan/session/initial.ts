// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

/**
 * What `/plan` looks like the instant it mounts.
 *
 * Three media persist a plan, and each of them used to be consulted from a
 * different place in `PlanPage`: twenty `useState` initialisers picked the
 * route, the boat and the departure, then a mount effect went back over the
 * same three sources to decide whether to restore results, rewrite the URL or
 * compute. The rules were correct but nowhere written down, `loadLastSimulation`
 * ran on every render, and none of it was testable. This module is that
 * decision, once, as a pure function.
 *
 * ## The three media
 *
 * | Medium | Written when | Lifetime |
 * |---|---|---|
 * | `sessionStorage` draft (`plan/draft.ts`) | on every edit, while results are stale | the tab |
 * | the `/plan` URL | after a successful computation | the link |
 * | `localStorage` cache (`plan/lastSimulation.ts`) | after a successful computation | the browser |
 *
 * ## Precedence
 *
 * | Field | Order |
 * |---|---|
 * | route (waypoints) | draft > URL (2 points or more) > cache (2 points or more) > empty |
 * | boat | custom polar (pinned) > draft > URL > cache > /config default |
 * | departure | draft > URL > cache > tomorrow, same hour, on the hour |
 * | time anchor | draft > departure |
 * | mode | URL (`compare`) > draft > cache > single |
 * | sweep range and step | URL (`from`, `to`, `step`) > draft > cache > derived from the departure |
 * | options of the route axis | URL (`alt`, `names`) > none |
 * | engine and efficiency | URL (`motor`, `eff`) > /config, for this plan only |
 *
 * Five rules cut across the table:
 *
 * - **The plan under way.** A kept plan whose departure has passed is the one
 *   being sailed (`underWay.ts`): it comes back whole, on its own departure,
 *   until well after its arrival, and nothing is computed. The settings of
 *   /config may have moved since, the comparison it was opened from may be in
 *   the address: neither takes it off the screen. Only another link, or the
 *   reader's own edits (the draft), do.
 * - **Freshness.** Any other departure behind us is never seeded: a draft left
 *   overnight or a bookmarked link from last week falls through to the default
 *   rather than putting the slider in the past. And nothing is computed for a
 *   date the reader did not choose: the page opens on the form.
 * - **The cache only speaks when the URL is silent.** The URL carries a route,
 *   so a link is authoritative over what this browser last computed; the cache
 *   is then read only to *restore results* for that same route, never to seed
 *   the route itself.
 * - **A draft only outranks the URL on its own route.** The draft is read at
 *   all only when the URL carries no waypoints, or when the URL's waypoints
 *   are the ones the draft was started from (`draft.originWaypoints`). A URL
 *   naming another route is a different plan, and following a link has to land
 *   on that link. Everything the draft holds is dropped together in that case,
 *   boat and departure included: half a draft would be neither plan.
 *
 *   A draft written before `originWaypoints` existed has an unknown origin and
 *   therefore loses to any URL that carries a route.
 *
 * | URL waypoints | Draft origin | Who seeds the session |
 * |---|---|---|
 * | none | anything | the draft |
 * | A, B | A, B | the draft |
 * | A, B | C, D | the URL |
 * | A, B | empty (drawn from scratch) | the URL |
 * | A, B | unknown (pre-`originWaypoints`) | the URL |
 *
 * - **A link to a comparison is a link to what it shows.** With a readable
 *   `compare`, the draft is not read at all, even on the same route. This
 *   does not cost a reload its edits: an edited plan leaves the comparison's
 *   parameters out of the address (`comparisonOnScreen`), so the reload finds
 *   the draft. A sweep that began before now starts at its first departure
 *   still ahead; one that has none left, or that the page could not run
 *   (`validateSweep`), is dropped and the plan opens.
 *
 * ## Restoring results
 *
 * Persisted results are handed back only when the cache is about the same
 * route, the same boat and the same `/config` fingerprint, the plan under way
 * apart. A plan arrived long ago is not handed back under another date: its
 * route is, on the form. A departure that
 * does not match the seeded one keeps the single-mode block out but leaves the
 * compare table in, unless the link names another sweep than the cached one.
 *
 * ## What the caller still has to do
 *
 * `mount.rewriteUrl` and `mount.fetch` say whether the address bar has to be
 * synced with the restored session and which computation is owed: the plan,
 * the sweep, or each option of the route axis. A restored draft asks for
 * neither: it is by construction the most recent state and it has no results,
 * so the page opens stale and waits for « Recalculer ».
 */

import type { LinkSettings, ParseResult, PlanCompare } from "../parseUrl";
import { isParsedOk } from "../parseUrl";
import type { PlanDraft } from "../draft";
import type { LastSimulation } from "../lastSimulation";
import { LAST_SIMULATION_LIMITS, waypointsEqual } from "../lastSimulation";
import { validateSweep } from "../validateSweep";
import { spanHours, windowCount, type CompareAxis } from "../compare/slots";
import { PLAN_TRACK_ID, type Track } from "../compare/tracks";
import type { PassageReport, ComplexityScore, Notice, PassageWindow } from "../types";
import type { PolarConfig } from "../../config/polarConfig";
import { initialPlanBoat, isPersoActive } from "../../config/polarConfig";
import type { TimeAnchor, PlanMode } from "../ModeToggle";
import { toNaiveLocal } from "../../domain/datetime";
import { isUnderWay } from "./underWay";

type RouteSource = "draft" | "url" | "cache" | "none";
type BoatSource = "polar" | "draft" | "url" | "cache" | "default";
type DepartureSource = "draft" | "url" | "cache" | "default";

export interface InitialSessionInput {
  /** Result of `parsePlanUrl(location.search)`. An unparseable query string is
      handled like an empty one for seeding, and reported through `urlError`. */
  url: ParseResult;
  /** This tab's uncommitted state, or null. */
  draft: PlanDraft | null;
  /** The persisted last simulation, read once. */
  cache: LastSimulation | null;
  polarConfig: PolarConfig;
  /** `activeModels + polarFingerprint` at mount, plus the link's own
      settings when it carries some (`currentConfigFingerprint`), used to
      reject results computed under other preferences. */
  configFingerprint: string;
  /** Epoch ms. Injected so the freshness rules are testable. */
  now: number;
}

export interface InitialSession {
  waypoints: [number, number][];
  /** The route the next draft will say it is an edit of: the restored draft's
      own origin, or the route this session was seeded with. */
  originWaypoints: [number, number][];
  archetype: string;
  /** Naive local "YYYY-MM-DDTHH:MM". In arrival mode this is a target ETA. */
  departure: string;
  timeAnchor: TimeAnchor;
  mode: PlanMode;
  /** Which comparison `mode` "compare" opens on. */
  compareAxis: CompareAxis;
  sweepEarliest: string;
  sweepLatest: string;
  sweepIntervalHours: number;
  /** The link opened on a comparison: the plan behind it is still owed, and
      the list brings the departure it chose into view. */
  fromCompareLink: boolean;
  /** The options a link compares, the plan's own route first; else empty. */
  tracks: Track[];
  /** The departure those options were compared on has passed: they wait for
      « Recalculer » on another one. */
  tracksStale: boolean;

  /** Results restored from the cache, all null when nothing was restored. */
  passage: PassageReport | null;
  complexity: ComplexityScore | null;
  windows: PassageWindow[] | null;
  metaWarnings: Notice[];
  /** The forecast the passage was computed on, and the one the windows were:
      two computations, two dates. */
  forecastUpdatedAt: string | null;
  windowsUpdatedAt: string | null;

  /** "Edited since the last computation". True for a restored draft. */
  isStale: boolean;
  /** Mobile only: skip the compact "pick a mode" step, we already have a route. */
  actionTaken: boolean;

  /** Map centre hint carried by the home compass FAB. */
  center: [number, number] | null;
  /** Engine and efficiency the link imposes on this plan, over /config. Never
      written to /config: they live in the address bar and nowhere else. */
  link: LinkSettings | null;
  /** Non-null when the query string could not be parsed. */
  urlError: string | null;

  mount: {
    /** Sync the address bar with the restored session (the URL was silent,
        or named a comparison whose dates may have been brought up to now). */
    rewriteUrl: boolean;
    /** Nothing usable was restored for this route: what to compute. */
    fetch: "single" | "sweep" | "tracks" | null;
  };

  sources: {
    route: RouteSource;
    boat: BoatSource;
    departure: DepartureSource;
  };
}

/** Slider lands on J+1 by default: a now-anchored start is rarely what a
    sailor wants when planning, and the "Maintenant" tick under the slider
    remains one click away. */
export function tomorrowRoundedLocal(now: number): string {
  const d = new Date(now);
  d.setDate(d.getDate() + 1);
  d.setMinutes(0, 0, 0);
  return toNaiveLocal(d);
}

/** Default end of a sweep: two days after its start. */
export function defaultSweepLatest(departure: string): string {
  const d = new Date(departure);
  d.setDate(d.getDate() + 2);
  return toNaiveLocal(d);
}

/** A departure is only seeded while it is still ahead of us. */
function isFuture(value: string | undefined | null, now: number): value is string {
  return !!value && new Date(value).getTime() >= now;
}

function isPast(value: string | undefined | null, now: number): boolean {
  return !!value && new Date(value).getTime() < now;
}

/** The link settings a fingerprint was taken with (`currentConfigFingerprint`),
    "" for none. */
function linkPart(fingerprint: string | undefined): string {
  return fingerprint?.split("|link:")[1] ?? "";
}

/** The kept simulation when its plan is under way and is the one asked for:
    by a silent address, or by a link to this very route, boat and departure. */
function planUnderWay(
  { url, cache, configFingerprint, now }: InitialSessionInput,
): (LastSimulation & { single: NonNullable<LastSimulation["single"]> }) | null {
  const single = cache?.single;
  if (!cache || !single || !isUnderWay(single.passage, now)) return null;
  if (linkPart(cache.configFingerprint) !== linkPart(configFingerprint)) return null;
  if (isParsedOk(url) && url.waypoints.length >= 2) {
    const sameTrip =
      waypointsEqual(cache.waypoints, url.waypoints) &&
      (url.archetype === "" || url.archetype === cache.archetype) &&
      url.departure === departureOf(single.passage);
    if (!sameTrip) return null;
  }
  return { ...cache, single };
}

/** The departure of a passage on the reader's clock. */
function departureOf(passage: PassageReport): string {
  return toNaiveLocal(new Date(passage.departure_time));
}

/** The comparison of a link as it stands now, or null when its dates no
    longer make a sweep this page would run. */
function currentCompare(compare: PlanCompare | null, now: number): PlanCompare | null {
  if (compare?.axis !== "slots") return compare;
  const { latest, intervalHours } = compare.sweep;
  const from = new Date(compare.sweep.earliest).getTime();
  const step = intervalHours * 3_600_000;
  // On the link's own grid, so the hours left are hours it showed.
  const earliest =
    from >= now
      ? compare.sweep.earliest
      : toNaiveLocal(new Date(from + Math.ceil((now - from) / step) * step));
  return validateSweep(earliest, latest, intervalHours, now).ok
    ? { axis: "slots", sweep: { earliest, latest, intervalHours } }
    : null;
}

export function resolveInitialSession(input: InitialSessionInput): InitialSession {
  const { url, draft, cache, polarConfig, configFingerprint, now } = input;

  const urlOk = isParsedOk(url);
  const urlWaypoints = urlOk ? url.waypoints : [];
  const urlHasWaypoints = urlWaypoints.length >= 2;
  const linkCompare = urlOk ? currentCompare(url.compare, now) : null;

  // A draft speaks for the route it was started from and for no other. An
  // unknown origin (a draft written before the field existed, or one drawn on
  // a blank page) loses to any URL that carries a route.
  const draftOwnsUrlRoute =
    !urlHasWaypoints ||
    (draft?.originWaypoints != null && waypointsEqual(draft.originWaypoints, urlWaypoints));
  const seedDraft = draftOwnsUrlRoute && linkCompare === null ? draft : null;

  const kept = planUnderWay(input);
  // A customized polar re-pins the boat: a plan computed on another is not
  // shown under its name (#220).
  const underWay =
    kept && !seedDraft && initialPlanBoat(polarConfig, kept.archetype, null) === kept.archetype
      ? kept
      : null;
  const compare = underWay ? null : linkCompare;

  // The cache seeds nothing while the URL carries a route: a shared link wins
  // over what this browser happens to have computed last.
  const seedCache = urlHasWaypoints ? null : cache;
  const useCachedRoute = !!(seedCache && seedCache.waypoints.length >= 2);

  // ── route ──────────────────────────────────────────────────────────────────
  let waypoints: [number, number][] = [];
  let routeSource: RouteSource = "none";
  if (seedDraft) {
    waypoints = seedDraft.waypoints;
    routeSource = "draft";
  } else if (urlHasWaypoints) {
    waypoints = urlWaypoints;
    routeSource = "url";
  } else if (useCachedRoute) {
    waypoints = seedCache.waypoints;
    routeSource = "cache";
  }

  // ── boat ───────────────────────────────────────────────────────────────────
  // A customized polar pins the boat to cfg.base, the hull the tuning was built
  // on and the one the selector displays, so a stale URL or cache slug from an
  // earlier session cannot silently re-board the plan on another boat (#220).
  const draftOrUrlSlug = seedDraft?.archetype ?? (urlOk ? url.archetype : null);
  const cachedSlug = useCachedRoute ? seedCache.archetype : null;
  const archetype = initialPlanBoat(polarConfig, draftOrUrlSlug, cachedSlug);
  const boatSource: BoatSource = isPersoActive(polarConfig)
    ? "polar"
    : draftOrUrlSlug
      ? seedDraft?.archetype
        ? "draft"
        : "url"
      : cachedSlug
        ? "cache"
        : "default";

  // ── departure ──────────────────────────────────────────────────────────────
  // Prefer the single-mode departure, then the sweep's earliest timestamp so a
  // compare-only cache still seeds the slider.
  const cachedDeparture = seedCache?.single
    ? departureOf(seedCache.single.passage)
    : seedCache?.compare?.sweepEarliest;
  let departure: string;
  let departureSource: DepartureSource;
  if (underWay) {
    departure = departureOf(underWay.single.passage);
    departureSource = urlHasWaypoints ? "url" : "cache";
  } else if (
    isFuture(seedDraft?.departure, now) ||
    // The plan under way, edited: still the same trip.
    (seedDraft && kept && seedDraft.departure === departureOf(kept.single.passage))
  ) {
    departure = seedDraft!.departure;
    departureSource = "draft";
  } else if (urlOk && isFuture(url.departure, now)) {
    departure = url.departure;
    departureSource = "url";
  } else if (compare?.axis === "slots") {
    // The departure chosen has passed, some of those compared have not.
    departure = compare.sweep.earliest;
    departureSource = "url";
  } else if (isFuture(cachedDeparture, now)) {
    departure = cachedDeparture;
    departureSource = "cache";
  } else {
    departure = tomorrowRoundedLocal(now);
    departureSource = "default";
  }

  // ── mode, anchor, sweep ────────────────────────────────────────────────────
  const timeAnchor: TimeAnchor = seedDraft?.timeAnchor ?? "departure";
  const mode: PlanMode = compare
    ? "compare"
    : underWay
      ? "single"
      : (seedDraft?.mode ?? seedCache?.mode ?? "single");
  const linkSweep = compare?.axis === "slots" ? compare.sweep : null;
  const sweepEarliest =
    linkSweep?.earliest ?? seedDraft?.sweepEarliest ?? seedCache?.compare?.sweepEarliest ?? departure;
  const sweepLatest =
    linkSweep?.latest ??
    seedDraft?.sweepLatest ??
    seedCache?.compare?.sweepLatest ??
    defaultSweepLatest(departure);
  const sweepIntervalHours =
    linkSweep?.intervalHours ??
    seedDraft?.sweepIntervalHours ??
    seedCache?.compare?.sweepIntervalHours ??
    3;

  const base = {
    waypoints,
    // A restored draft keeps pointing at the route it was started from; a
    // session seeded from the URL or the cache makes that route its own origin.
    originWaypoints: seedDraft ? (seedDraft.originWaypoints ?? []) : waypoints,
    archetype,
    departure,
    timeAnchor,
    mode,
    compareAxis: compare?.axis ?? "slots",
    sweepEarliest,
    sweepLatest,
    sweepIntervalHours,
    fromCompareLink: compare !== null,
    tracks: [] as Track[],
    tracksStale: false,
    passage: null,
    complexity: null,
    windows: null,
    metaWarnings: [] as Notice[],
    forecastUpdatedAt: null,
    windowsUpdatedAt: null,
    isStale: seedDraft != null,
    actionTaken:
      urlHasWaypoints || useCachedRoute || (seedDraft?.waypoints.length ?? 0) >= 2,
    center: urlOk ? url.center : null,
    link: urlOk ? url.link : null,
    urlError: urlOk ? null : url.error,
    mount: { rewriteUrl: false, fetch: null },
    sources: { route: routeSource, boat: boatSource, departure: departureSource },
  } satisfies InitialSession;

  // ── results ────────────────────────────────────────────────────────────────

  // Path 0, a draft was restored, meaning it also owns the route the URL asks
  // for. It is this tab's most recent state, and by definition it has no
  // results yet. Hydrating the URL's or the cache's
  // results on top would show a passage that does not match the route on
  // screen, and computing would spend a request the user did not ask for.
  if (seedDraft) return base;

  // The plan being sailed: read, never recomputed by itself.
  if (underWay) {
    const { passage, complexity, forecastUpdatedAt } = underWay.single;
    return {
      ...base,
      passage,
      complexity,
      windows: underWay.compare?.windows ?? null,
      metaWarnings: underWay.compare?.metaWarnings ?? [],
      forecastUpdatedAt,
      windowsUpdatedAt: underWay.compare?.forecastUpdatedAt ?? null,
      mount: { rewriteUrl: !urlHasWaypoints, fetch: null },
    };
  }

  // Path A, the URL carries a route. Respect it, restore from cache when the
  // cache is about the same route + boat + preferences, otherwise compute. The
  // boat compared here is the resolved one, not the raw URL slug: a customized
  // polar overrides the URL's boat and the results shown must be the ones
  // computed on the boat the recap displays (#220).
  if (urlHasWaypoints) {
    // An old link or bookmark: its departure has passed and the slider fell
    // back to tomorrow, a date nobody asked for. The route is on the map, the
    // reader picks a departure and computes.
    const oldLink = urlOk && isPast(url.departure, now);
    const matches =
      cache &&
      waypointsEqual(cache.waypoints, urlWaypoints) &&
      cache.archetype === archetype &&
      // Reject the cache if the user tweaked /config since the simulation ran:
      // the persisted result is stale relative to the active preferences. A
      // missing fingerprint is a pre-config-era cache and never matches.
      cache.configFingerprint === configFingerprint;
    if (compare) return withComparison(base, compare, matches ? cache : null, oldLink, now);
    if (matches) {
      // The single-mode block is restored only when its departure is the one
      // seeded above: the URL owns the departure here, and showing a passage
      // computed for another hour under that slider would be a lie. The sweep
      // table has no such constraint, its range is not encoded in the URL.
      const restored = restoreFrom(cache, { requireDepartureMatch: departure });
      if (cache.single || cache.compare) return { ...base, ...restored };
    }
    return { ...base, mount: { rewriteUrl: false, fetch: oldLink ? null : "single" } };
  }

  // Path B, the URL is silent and the cache supplied the route. Sync the
  // address bar so reload and share work, and skip the network.
  if (useCachedRoute) {
    // A plan arrived long ago leaves its route, and its comparison if some of
    // the departures compared are still ahead. Under tomorrow's date its
    // figures would read as tomorrow's.
    if (isPast(cachedDeparture, now)) {
      const ahead =
        seedCache.configFingerprint === configFingerprint &&
        seedCache.archetype === archetype &&
        (seedCache.compare?.windows.some((w) => isFuture(w.departure, now)) ?? false);
      const kept = ahead ? restoreFrom({ ...seedCache, single: undefined }, {}) : null;
      return { ...base, ...kept, mode: ahead ? mode : "single" };
    }
    // Discard the persisted results and recompute when /config changed since
    // the cache was written, or when the cached simulation ran on another boat
    // than the seeded one (a customized polar re-pins the boat to its base, and
    // the cached run may predate the fix for #220). Route, boat and departure
    // stay seeded either way.
    if (seedCache.configFingerprint !== configFingerprint || seedCache.archetype !== archetype) {
      return { ...base, mount: { rewriteUrl: true, fetch: "single" } };
    }
    // No departure check here, unlike path A: the departure itself was seeded
    // from this very cache.
    const restored = restoreFrom(seedCache, {});
    // A cache that kept the route but none of its results (they predate a
    // server change the app depends on, see `hasSeaVerdict`) is a route to
    // compute, not a plan to show empty.
    const nothingRestored = restored.passage == null && restored.windows == null;
    return {
      ...base,
      ...restored,
      mount: { rewriteUrl: true, fetch: nothingRestored ? "single" : null },
    };
  }

  return base;
}

/** A session opened on the comparison its link names. `cache` is null unless
    it is about this route, boat and preferences. */
function withComparison(
  base: InitialSession,
  compare: PlanCompare,
  cache: LastSimulation | null,
  oldLink: boolean,
  now: number,
): InitialSession {
  const restored = cache ? restoreFrom(cache, { requireDepartureMatch: base.departure }) : null;
  if (compare.axis === "tracks") {
    const createdAt = toNaiveLocal(new Date(now));
    const drawn = { createdAt, passage: null, complexity: null, forecastUpdatedAt: null, error: null };
    return {
      ...base,
      ...restored,
      tracks: [
        {
          ...drawn,
          id: PLAN_TRACK_ID,
          name: compare.name,
          waypoints: base.waypoints,
          passage: restored?.passage ?? null,
          complexity: restored?.complexity ?? null,
          forecastUpdatedAt: restored?.forecastUpdatedAt ?? null,
        },
        ...compare.alternatives.map((a, i) => ({ ...drawn, ...a, id: `link${i + 1}` })),
      ],
      tracksStale: oldLink,
      mount: { rewriteUrl: !oldLink, fetch: oldLink ? null : "tracks" },
    };
  }
  // The cache keeps a bounded number of departures: a longer sweep comes back
  // cut, and the end of the list would be missing without a word.
  const { earliest, latest, intervalHours } = compare.sweep;
  const swept = cache?.compare;
  const sameSweep =
    swept !== undefined &&
    swept.sweepEarliest === earliest &&
    swept.sweepLatest === latest &&
    swept.sweepIntervalHours === intervalHours &&
    windowCount(spanHours(earliest, latest), intervalHours) <= LAST_SIMULATION_LIMITS.MAX_WINDOWS;
  return {
    ...base,
    ...restored,
    ...(sameSweep ? null : { windows: null, windowsUpdatedAt: null, metaWarnings: [] }),
    mount: { rewriteUrl: true, fetch: sameSweep ? null : "sweep" },
  };
}

/** The subset of the state that comes back from a matching cache. */
function restoreFrom(
  cache: LastSimulation,
  opts: { requireDepartureMatch?: string },
): Pick<
  InitialSession,
  "passage" | "complexity" | "windows" | "metaWarnings" | "forecastUpdatedAt" | "windowsUpdatedAt"
> {
  const single =
    cache.single &&
    (opts.requireDepartureMatch === undefined ||
      departureOf(cache.single.passage) === opts.requireDepartureMatch)
      ? cache.single
      : null;
  return {
    passage: single?.passage ?? null,
    complexity: single?.complexity ?? null,
    windows: cache.compare?.windows ?? null,
    metaWarnings: cache.compare?.metaWarnings ?? [],
    forecastUpdatedAt: single?.forecastUpdatedAt ?? null,
    windowsUpdatedAt: cache.compare?.forecastUpdatedAt ?? null,
  };
}
