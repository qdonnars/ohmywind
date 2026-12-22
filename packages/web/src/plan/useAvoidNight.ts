// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { useAvoidNightPreference } from "../config/useAvoidNightPreference";
import { usePlan } from "./session/planContext";

/** Whether the plan on screen tells its departures and arrivals at night:
    the link's word when it has one, else the reader's setting, the rule of
    the engine and the efficiency (`LinkSettings`). */
export function useAvoidNight(): boolean {
  const { state } = usePlan();
  const setting = useAvoidNightPreference();
  return state.link?.avoidNight ?? setting;
}
