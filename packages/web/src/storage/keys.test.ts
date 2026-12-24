// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { describe, expect, it } from "vitest";
import {
  LEGACY_STORAGE_KEYS,
  LOCAL_STORAGE_KEYS,
  SESSION_STORAGE_KEYS,
  STORAGE_KEYS,
} from "./keys";

describe("storage key registry", () => {
  it("pins the shipped names, so a rename cannot be silent", () => {
    // These strings are on users' machines. Changing one without a migration
    // loses their boat, their spots or their last plan, and the loss shows up
    // as "the app forgot everything" with nothing in the console. The literals
    // are repeated here on purpose: this is the test that turns a rename into
    // a deliberate act.
    expect(LOCAL_STORAGE_KEYS).toEqual({
      theme: "ow_theme",
      timezone: "ow_tz",
      lang: "ow_lang",
      geolocDeclined: "ow_geoloc_declined_v1",
      seamarks: "ow_seamarks_v2",
      seamarksExplore: "ow_seamarks_explore_v1",
      seamarksPlan: "ow_seamarks_plan_v1",
      marcCoverage: "ow_marc_coverage_v1",
      polarConfig: "ow_polar_config_v1",
      modelConfig: "ow_model_config_v1",
      lastSpot: "ow_last_spot_v1",
      waypointDepths: "ow_waypoint_depths_v1",
      drawerHeight: "ow_drawer_vh_v1",
      sidebarWidth: "ow_sidebar_px_v1",
      lastView: "ow_last_view_v1",
      lastSimulation: "ow_last_simulation_v1",
      customSpots: "ohmywind_custom_spots",
      onboarding: "ohmywind:onboarding-v1",
      compareHint: "ow_compare_hint_v1",
      stepsSwipeHint: "ow_steps_swipe_hint_v1",
      compare: "ow_compare_v1",
      whatsNewSeen: "ow_whats_new_seen_v1",
      keepAwake: "ow_keep_awake",
      avoidNight: "ow_avoid_night",
      reviewPrompt: "ow_review_prompt_v1",
      nativeBackup: "ow_native_backup_v1",
      shellImport: "ow_shell_import_v1",
      installInvite: "ow_install_invite_v1",
      reportQueue: "ow_report_queue_v1",
    });
    expect(SESSION_STORAGE_KEYS).toEqual({
      aboutReturnPath: "ow_about_return_to",
      currentsReturnPath: "ow_currents_return_to",
      currentsReturnView: "ow_currents_return_view",
      exploreView: "ow_explore_view",
      planDraft: "ow_plan_draft_v1",
      storeApp: "ow_store_app",
      restoredLaunch: "ow_restored_launch",
    });
  });

  it("never reuses a name across the two stores", () => {
    expect(new Set(STORAGE_KEYS).size).toBe(STORAGE_KEYS.length);
  });

  it("keeps legacy names distinct from the live ones", () => {
    for (const legacy of Object.values(LEGACY_STORAGE_KEYS)) {
      expect(STORAGE_KEYS).not.toContain(legacy);
    }
  });

  it("lists every key of both stores", () => {
    expect(STORAGE_KEYS).toHaveLength(
      Object.keys(LOCAL_STORAGE_KEYS).length + Object.keys(SESSION_STORAGE_KEYS).length,
    );
  });
});
