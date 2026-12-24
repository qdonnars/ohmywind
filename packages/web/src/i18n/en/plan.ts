// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import type { plan as frPlan } from "../fr/plan";

export const plan: Record<keyof typeof frPlan, string> = {
  // ── PlanPage ──────────────────────────────────────────────────────────────
  "plan.page.urlError.title": "Invalid URL",
  "plan.page.urlError.back": "← Explore the weather",
  "plan.page.hint.placeStart.click": "Click to place the departure",
  "plan.page.hint.placeStart.touch": "Tap to place the departure",
  "plan.page.hint.drawRoute.click": "Click to draw your route",
  "plan.page.hint.drawRoute.touch": "Tap to draw your route",
  "plan.panel.resize": "Resize the panel",

  // ── Totals: panel block and mobile strip ──────────────────────────────────
  "plan.hero.distance": "Distance",
  "plan.hero.duration": "Duration",
  "plan.hero.arrival": "Arrival",

  // ── Segment bar, under the totals ─────────────────────────────────────────
  "plan.segmentBar.groupLabel": "Passage steps, a click opens the step",
  "plan.segmentBar.progressLabel": "Wind distribution by segment",
  "plan.segmentBar.stepLabel":
    "Leg {from}→{to}, step {index} of {total}, {start} → {end}, {tws} kn",
  "plan.segmentBar.timeLabel": "{start} → {end}, {tws} kn",

  // ── Panel states ──────────────────────────────────────────────────────────
  "plan.states.empty.title": "Draw your route",
  "plan.states.empty.body.click":
    "Click the map to place a departure and an arrival. You can then compute the passage, then compare other departures or other routes.",
  "plan.states.empty.body.touch":
    "Tap the map to place a departure and an arrival. You can then compute the passage, then compare other departures or other routes.",
  "plan.states.error.title": "Error",
  "plan.states.computing.title": "Calculating",
  "plan.states.computing.slow":
    "This is taking longer than usual. The server may be waking up, which takes one to two minutes, or your connection is slow.",
  "plan.states.waking.title": "The weather server is waking up",
  "plan.states.waking.body":
    "It was asleep: the computation restarts by itself in {seconds} s (attempt {attempt} of {max}).",
  "plan.states.waking.retryNow": "Retry now",
  "plan.recap.edit": "Edit",

  // ── Mode picker and time anchor ───────────────────────────────────────────
  "plan.timeAnchor.tablist": "Time anchor",
  "plan.timeAnchor.departure.title": "Set the departure",
  "plan.timeAnchor.departure.sub": "Work out the passage time",
  "plan.timeAnchor.arrival.title": "Set the arrival",
  "plan.timeAnchor.arrival.sub": "How late can you leave?",

  // ── Steps of a leg ────────────────────────────────────────────────────────
  "plan.steps.stepLabel": "Step {index} of {total}, {time}",
  "plan.steps.wholeLeg": "Whole leg",
  "plan.steps.all": "All",
  "plan.steps.table.label": "Steps of the leg, hour by hour",
  "plan.steps.prev": "Previous step",
  "plan.steps.next": "Next step",
  "plan.steps.more": "See the next steps",
  "plan.steps.swipeHint": "Swipe left to see each step",
  "plan.steps.carousel": "carousel",
  "plan.steps.carouselLabel": "Leg detail, step by step",

  // ── Map ───────────────────────────────────────────────────────────────────
  "plan.map.waypoint.remove": "Remove this waypoint",
  "plan.map.waypoint.removed": "Waypoint {n} removed",
  "plan.map.waypoint.undo": "Undo",
  "plan.map.windScale": "Wind scale of the track, in knots: {bounds}",

  // ── Plan actions over the map (phone) ─────────────────────────────────────
  "plan.actions.compare": "Compare",
  "plan.actions.newRoute": "New route",
  "plan.actions.slotsSub": "Same track, other times",
  "plan.actions.tracksSub": "Same time, another track",
  "plan.stale.title": "The route has changed",
  "plan.stale.body": "Durations and conditions need updating.",
  "plan.results.refresh": "Refresh",
  "plan.toast.routeCleared": "Route cleared",
  "plan.toast.routeRestored": "Route restored",
  // ── Another route (phone) ─────────────────────────────────────────────────
  "plan.tracks.intro": "Tap an option to see it on the map, then <b>keep the one that suits you</b>.",
  "plan.tracks.pending": "selected",
  "plan.tracks.vsPlan": "Compared with the plan:",
  "plan.tracks.earlier": "{time} earlier",
  "plan.tracks.later": "{time} later",
  "plan.tracks.back": "Back to the plan",
  "plan.tracks.retain": "Keep option {n}",
  "plan.tracks.retainNamed": "Keep “{name}”",
  "plan.toast.optionKept": "Option {n} kept",
  "plan.toast.namedOptionKept": "Route kept: {name}",
  "plan.toast.optionRestored": "Previous route restored",
  // ── Other departures (phone) ──────────────────────────────────────────────
  "plan.departures.frozenRoute": "Route frozen",
  "plan.departures.legs.one": "{count} leg",
  "plan.departures.legs.other": "{count} legs",
  "plan.departures.pending": "selected",
  "plan.departures.shorter": "{time} shorter",
  "plan.departures.longer": "{time} longer",
  "plan.departures.retain": "Keep {time}",
  "plan.toast.departureKept": "Departure {time} kept",
  "plan.toast.departureRestored": "Previous departure restored",

  // ── Comparison window validation ──────────────────────────────────────────
  "plan.sweep.errors.missingWindow": "Enter a departure window.",
  "plan.sweep.errors.invalidDates": "Invalid dates.",
  "plan.sweep.errors.latestBeforeEarliest":
    "The “latest” must come after the “earliest”.",
  "plan.sweep.errors.beyondHorizon":
    "The forecast is only reliable {days} days ahead. Pick an earlier date.",
  "plan.sweep.errors.tooManyWindows":
    "Too many windows to compare ({windows}). Shorten the window or increase the step.",

  // ── URL parsing ───────────────────────────────────────────────────────────
  "plan.url.errors.tooFewWaypoints": "At least 2 waypoints required",
  "plan.url.errors.invalidWaypoint": 'invalid waypoint: "{value}"',
  "plan.url.errors.latitudeOutOfRange": "latitude out of range: {value}",
  "plan.url.errors.longitudeOutOfRange": "longitude out of range: {value}",
  "plan.url.errors.invalidWaypoints": "Invalid waypoints: {detail}",

  // ── Passage API errors ────────────────────────────────────────────────────
  "plan.api.errors.retryDelay.vague": "Wait a few minutes before starting again.",
  "plan.api.errors.retryDelay.seconds.one": "Wait {count} second before starting again.",
  "plan.api.errors.retryDelay.seconds.other": "Wait {count} seconds before starting again.",
  "plan.api.errors.retryDelay.minutes.one": "Wait {count} minute before starting again.",
  "plan.api.errors.retryDelay.minutes.other": "Wait {count} minutes before starting again.",
  "plan.api.errors.serverStatus": "Server error {status}",
  "plan.api.errors.forecastHorizon":
    "The weather service could not cover this period. Pick a closer date (up to about 10 days, depending on the model). To keep your planning, do not reload the page until you have adjusted the date.",
  "plan.api.errors.noModelCovered":
    "No weather model provides wind over part of this route, which probably lies outside their coverage. Check where the waypoints are, then run the calculation again.",
  "plan.api.errors.tooFewWaypoints":
    "Place at least 2 waypoints on the map to compute a route.",
  "plan.api.errors.waypointOutOfRange":
    "A waypoint lies outside valid coordinates. Place it again on the map.",
  "plan.api.errors.tooManyWaypoints":
    "Too many waypoints on this route. Remove a few of them to simplify it.",
  "plan.api.errors.routeTooLong":
    "This route is too long to plan in one go. Split the trip into several legs and plan them one at a time.",
  "plan.api.errors.rateLimited": "Too many computations one after the other. {delay}",
  "plan.api.errors.unknownArchetype":
    "Unknown boat type. Select an archetype from the list.",
  "plan.api.errors.invalidDatetime": "Invalid date. Check the format of the date fields.",
  "plan.api.errors.naiveDatetime": "The arrival time must include the time zone.",
  "plan.api.errors.sweepTooLarge":
    "Too many windows to compare. Shorten the window or increase the sampling step.",
  "plan.api.errors.upstreamTimeout":
    "The weather service took too long to answer. Try again in a moment.",
  "plan.api.errors.upstreamRateLimited":
    "The weather service is temporarily throttling our requests. This is not down to your usage, try again in a few minutes.",
  "plan.api.errors.upstreamUnavailable":
    "The server is momentarily unreachable, it may be restarting. {delay}",
  "plan.api.errors.bodyTooLarge":
    "The route is too detailed to be sent. Remove a few waypoints or shorten the period.",
  "plan.api.errors.invalidForecastCache":
    "The weather data prepared by the browser was rejected. Try again: the computation will start from the server's data.",
  "plan.api.errors.serverUnavailable":
    "The weather server is unavailable. Try again in a moment.",
  "plan.api.errors.networkUnreachable":
    "Cannot reach the server. Check your connection, then try again.",
  "plan.api.errors.invalidResponse":
    "The server returned an unexpected response. Try again in a moment.",
  "plan.notice.passage.long_route":
    "long route ({route_nm} nm): {points} weather points sampled (~{spacing_nm} nm apart) instead of every {requested_nm} nm, to limit API requests.",
  "plan.notice.passage.light_wind":
    "light wind: minimum speed {min_speed_kn} kn, a very slow passage",
  "plan.notice.passage.outdated_forecast":
    "the weather service is not answering: this calculation uses the last forecast received, at {time} UTC. Run it again a little later for a newer one.",
  "plan.notice.passage.stale_wind":
    "the wind forecast used ends before this route does: over {nm} nm the calculation keeps its last hours, up to {gap_h} h old. The duration and difficulty there are approximate. Run the plan again closer to departure.",
  "plan.notice.passage.model_fallback":
    "model {model} has no data at {fallback_count}/{total} points (probably outside its coverage); automatic fallback to {others}",
  "plan.notice.currents.tide_only":
    "general current and wave drift unavailable over {nm} nm: only the tide is counted there, and the arrival time is slightly less certain. Run the plan again later.",
  "plan.notice.currents.underestimated": "Current stronger than forecast ({zones}): it reaches {spring_range} kn there at springs, and our sources see far less. The arrival time is computed with their value, which is too weak. Check the sailing directions or local tidal tables.",
  "plan.notice.currents.unknown": "Current unknown ({zones}): none of our sources describes the real stream there, so the arrival time is computed without current at that point. Check the sailing directions or local tidal tables.",
  "plan.notice.currents.unknown_water": "Current unknown on {count} leg(s): the tidal model does not describe this water (a river beyond its domain, a basin, a lock), so the arrival time is computed without current there. Check the sailing directions or local tidal tables.",
  "plan.notice.currents.overpowered":
    "current stronger than the boat: {current_range} kn over {nm} nm, for {speed_range} kn through the water. The drawn route cannot be held while that current lasts, and the duration there is approximate.",
  "plan.notice.complexity.wind.3": "Fresh wind: TWS {tws_range} kn over {nm} nm",
  "plan.notice.complexity.wind.4": "Strong wind: TWS {tws_range} kn over {nm} nm",
  "plan.notice.complexity.wind.5": "Very strong wind: TWS {tws_range} kn over {nm} nm",
  "plan.notice.complexity.wind.3.gusts":
    "Fresh wind: TWS {tws_range} kn, gusts {gust_range} kn over {nm} nm",
  "plan.notice.complexity.wind.4.gusts":
    "Strong wind: TWS {tws_range} kn, gusts {gust_range} kn over {nm} nm",
  "plan.notice.complexity.wind.5.gusts":
    "Very strong wind: TWS {tws_range} kn, gusts {gust_range} kn over {nm} nm",
  "plan.notice.strong_gust": "Strong gusts: {gust_range} kn over {nm} nm",
  "plan.notice.complexity.sea.3": "Moderate sea: Hs {hs_range} m over {nm} nm",
  "plan.notice.complexity.sea.4": "Rough sea: Hs {hs_range} m over {nm} nm",
  "plan.notice.complexity.sea.5": "Very rough sea: Hs {hs_range} m over {nm} nm",
  "plan.notice.complexity.current":
    "Wind against current: on legs totalling {nm} nm, current running against the wind, {current_range} kn at its strongest, choppy sea likely",
  "plan.notice.complexity.chop_short":
    "Short chop: Hs {hs_range} m at Tp {tp_range} s over {nm} nm, uncomfortable sea",
  "plan.notice.complexity.chop_following":
    "Following chop: Hs {hs_range} m at Tp {tp_range} s over {nm} nm",
  "plan.notice.sweep.widened_interval":
    "sampling widened to every {effective_h} h (instead of {requested_h} h): the route has {segments} legs, too many to simulate that many slots.",
  "plan.notice.sweep.skipped_windows":
    "{skipped} slot(s) skipped for lack of forecast coverage (beyond the horizon): showing the {kept} remaining.",
  "plan.notice.sweep.no_window_near_eta":
    "no slot arrives within ±2 h of target_eta={target_eta}; all {count} slots returned",
  "plan.notice.route.departure_moved":
    "The departure was on land: it was moved {distance_m} m to the nearest open water.",
  "plan.notice.route.arrival_moved":
    "The arrival was on land: it was moved {distance_m} m to the nearest open water.",
  "plan.notice.route.leg_retraced":
    "Leg {leg} crossed land: it was retraced at sea, {retraced_nm} nm instead of {straight_nm} nm in a straight line.",
};
