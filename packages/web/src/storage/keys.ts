// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

/**
 * Every `localStorage` and `sessionStorage` key the app writes, in one place.
 *
 * Until now each module minted its own literal, and the fifteen keys had drifted
 * into three naming schemes (`ow_*`, `ohmywind_*`, `ohmywind:*`) with versioning
 * applied to some and not others. Nothing enforced uniqueness, nothing listed
 * what a "clear my data" would have to remove, and a rename had to be found by
 * grep. The registry fixes the three at once: the names are visible side by
 * side, `STORAGE_KEYS` is the exhaustive list, and TypeScript rejects a typo.
 *
 * Conventions for a new key:
 *
 * - prefix `ow_`, snake_case, and a `_vN` suffix as soon as the value is
 *   structured (anything JSON). A bare scalar whose meaning cannot change (a
 *   theme name, a boolean) may go unversioned.
 * - bump `_vN` rather than reinterpret an existing payload, and give the reader
 *   a migration. `config/polarConfig.ts` is the model to copy: it carries its
 *   own v1 to v3 upgrade path with sanitisers.
 * - a key renamed from an older release goes in `LEGACY_STORAGE_KEYS` and gets
 *   a one-shot `migrateLegacyKey` call, so a returning user keeps their data.
 * - a new `localStorage` key also needs an entry in `storage/transfer.ts`,
 *   which decides whether it follows the reader into the native app. The
 *   compiler refuses the build until that decision is written down.
 *
 * Not listed here, on purpose: `history.state` markers (`ohmywind:layer`, see
 * `hooks/useBackDismiss.ts`) are navigation state, not storage, and cookies are
 * centralised in `utils/cookies.ts`.
 */

/** Keys written to `window.localStorage`, i.e. kept across sessions. */
export const LOCAL_STORAGE_KEYS = {
  /** `"dark" | "light"`. Read before first paint, so it stays a bare scalar. */
  theme: "ow_theme",
  /** `TimezoneMode`: which clock the forecast tables display. */
  timezone: "ow_tz",
  /** `Lang` code ("fr", "en", ...) picked in /config. Absent until the reader
      chooses: the browser language decides meanwhile. Bare scalar. */
  lang: "ow_lang",
  /** `"1"` once the user has declined geolocation, so we stop asking. */
  geolocDeclined: "ow_geoloc_declined_v1",
  /** Sea marks overlay on both maps: `"1"` Always, `"0"` Never; absent
      means the default (`config/seamarkPreference.ts`). Bare scalar. */
  seamarks: "ow_seamarks_v2",
  /** Former per-map flags (`"1"`/`"0"`), superseded by `seamarks`. Never
      written again, only read while `seamarks` is absent, to carry an
      explicit choice over; still transferred and backed up for that reason. */
  seamarksExplore: "ow_seamarks_explore_v1",
  seamarksPlan: "ow_seamarks_plan_v1",
  /** Cached MARC atlas coverage (tiles + bbox), refreshed on a TTL. */
  marcCoverage: "ow_marc_coverage_v1",
  /** Boat configuration: archetype, polar overrides, efficiency. v1 to v3. */
  polarConfig: "ow_polar_config_v1",
  /** Weather model order and enabled set. */
  modelConfig: "ow_model_config_v1",
  /** Last spot opened, so the app reopens where the user left off. */
  lastSpot: "ow_last_spot_v1",
  /** Soundings once shown under the waypoints. They are gone (a 115 m grid
      hides rocks), nothing writes the key any more; it stays listed so the
      transfer and the backup of a storage that still holds it skip it. */
  waypointDepths: "ow_waypoint_depths_v1",
  /** Height of the mobile plan drawer, in vh. */
  drawerHeight: "ow_drawer_vh_v1",
  /** Width of the desktop plan sidebar, in px. */
  sidebarWidth: "ow_sidebar_px_v1",
  /** Last of the two main views (explorer, or the plan with its URL), so the
      app reopens on it. See `offline/lastView.ts`. */
  lastView: "ow_last_view_v1",
  /** Last computed passage, replayed on reopening `/plan`. Versioned, capped. */
  lastSimulation: "ow_last_simulation_v1",
  /** User-created spots. Pre-rebrand name, kept: renaming costs a migration
      for no gain, and the value is a plain array. */
  customSpots: "ohmywind_custom_spots",
  /** `"done"` once the welcome of the first visit has been answered, or the
      former planner hint shown. See `config/firstVisit.ts`. */
  onboarding: "ohmywind:onboarding-v1",
  /** `"done"` once the comparison hint had been dismissed or the comparison
      opened. The hint is gone (its shelf life ended on 2026-10-19), nothing
      writes the key any more; it stays listed so the transfer and the
      backup of a storage that still holds it keep treating it as known. */
  compareHint: "ow_compare_hint_v1",
  /** `"done"` once the reader has moved through the steps of a leg (swiped
      the cards, an arrow, a column): the nudge of the carousel and its
      « Glissez vers la gauche » line stop for good. Bare scalar. */
  stepsSwipeHint: "ow_steps_swipe_hint_v1",
  /** Comparison page settings: step, hour window, sea band, unticked spots. */
  compare: "ow_compare_v1",
  /** Last app version (x.y.z) whose "Quoi de neuf" this browser has seen.
      Behind the dot on the menu entry, see `config/whatsNewSeen.ts`. */
  whatsNewSeen: "ow_whats_new_seen_v1",
  /** `"0"` when the reader turned off "keep the screen on" for computed plans,
      `"1"` when turned back on; absent means on. Bare scalar. */
  keepAwake: "ow_keep_awake",
  /** `"1"` when the reader avoids the night (« Bateau »): the departures and
      arrivals at night join the alerts; `"0"` or absent means they do not.
      See `config/avoidNightPreference.ts`. Bare scalar. */
  avoidNight: "ow_avoid_night",
  /** Native shell only: first launch of the app, plans computed and the app
      version the store rating was last requested for. Written by the shell
      only, never carried over nor restored. See `native/reviewPrompt.ts`. */
  reviewPrompt: "ow_review_prompt_v1",
  /** Native shell only: `"1"` once this storage is covered by the copy kept
      in the app's native storage. Its absence at start means the storage was
      wiped. See `native/nativeBackup.ts`. */
  nativeBackup: "ow_native_backup_v1",
  /** Native shell only: where the one-shot import of the data left in Chrome
      by the former Android app stands. See `native/shellImport.ts`. */
  shellImport: "ow_shell_import_v1",
  /** Epoch milliseconds of the last answer to the invitation to install the
      store app (either button, or back): it stays away for a while after.
      Site on a phone only, see `install/invite.ts`. */
  installInvite: "ow_install_invite_v1",
  /** What the reader reported of a current with no network, waiting to be
      sent. Capped in number and in age, see `report/queue.ts`. */
  reportQueue: "ow_report_queue_v1",
} as const;

/** Name of a `localStorage` entry, as the code refers to it. */
export type LocalStorageKeyName = keyof typeof LOCAL_STORAGE_KEYS;

/** Keys written to `window.sessionStorage`, i.e. dropped when the tab closes. */
export const SESSION_STORAGE_KEYS = {
  /** Where `/a-propos` returns to: the page the menu opened it from. */
  aboutReturnPath: "ow_about_return_to",
  /** Where `/methodologie/courants` returns to: the page of the app that led
      there. See `config/currentsLinks.ts`. */
  currentsReturnPath: "ow_currents_return_to",
  /** Set when that way back leads to the currents of a spot. */
  currentsReturnView: "ow_currents_return_view",
  /** `"currents"` when the explorer is to open on its currents rather than
      on the wind. Read once, then dropped. See `config/currentsLinks.ts`. */
  exploreView: "ow_explore_view",
  /** Waypoints drawn but not yet computed, so a service worker update or a
      reload does not throw away work in progress. */
  planDraft: "ow_plan_draft_v1",
  /** `"1"` in a tab the Android TWA opened. Its launch referrer is only
      there on the first load, a reload would lose it. See `install/platform.ts`. */
  storeApp: "ow_store_app",
  /** `"1"` across the reload the native shell does after restoring a wiped
      storage, so that reload counts as the launch it interrupted. One-shot,
      see `offline/lastView.ts`. */
  restoredLaunch: "ow_restored_launch",
} as const;

/**
 * Keys from an earlier release, migrated once on read. Never written again.
 * See `utils/localStorageMigration.ts`.
 */
export const LEGACY_STORAGE_KEYS = {
  customSpots: "openwind_custom_spots",
  onboarding: "openwind:onboarding-v1",
} as const;

/** Every key the app owns, for tests and for a future "erase my data". */
export const STORAGE_KEYS: readonly string[] = [
  ...Object.values(LOCAL_STORAGE_KEYS),
  ...Object.values(SESSION_STORAGE_KEYS),
];
