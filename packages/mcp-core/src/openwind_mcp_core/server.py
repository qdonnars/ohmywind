# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""MCP server factory.

`build_server()` returns an `MCPServer` instance with all tools registered. It is
cloud-agnostic: no Gradio, no `huggingface_hub`. The HF Spaces wrapper, the
local stdio runner, and any future deployment all import this same factory.

Tools exposed (V1):

1. ``list_boat_archetypes`` — descriptive list for LLM mapping ("Sun Odyssey 32"
   → ``cruiser_30ft``). No server-side mapping table.
2. ``get_marine_forecast`` — wind+sea around a point/window for one or more models,
   with current and tide where they matter.
3. ``get_tidal_stream`` — tidal stream and tide at a point, from the tidal
   atlases and the global model held here: no weather request.
4. ``plan_passage`` — single-shot end-to-end: timing along the polyline,
   1-5 complexity score, rendered MCP App widget, and ohmywind.fr deep-link.

## Rich rendering (MCP Apps)

``plan_passage`` declares ``_meta.ui.resourceUri`` pointing at
``ui://openwind/plan-passage`` — a sandboxed HTML resource that renders the
plan inline: the routes and departures compared, the figures of the one chosen
and a map of the route the model drew. Hosts that support the MCP Apps spec (Claude,
Claude Desktop, ChatGPT, VS Code Copilot, Goose, Postman, MCPJam — see the
`extension client matrix`_) render the widget inline. Hosts that do NOT
support MCP Apps (Cursor, Le Chat, terminal, …) silently fall back to the
tool's text response: a compact summary plus the ``openwind_url`` deep link.

The dead-on-arrival ``html`` field that older versions returned has been
dropped — relying on every host to render arbitrary HTML in chat was fragile
by design (see PR #74 for the full reasoning).

.. _extension client matrix: https://modelcontextprotocol.io/extensions/client-matrix
"""

from __future__ import annotations

import functools
import itertools
import json
import logging
import math
import os
import re
import textwrap
from collections.abc import Sequence
from dataclasses import replace
from datetime import UTC, datetime, timedelta, tzinfo
from importlib.metadata import version as distribution_version
from typing import Annotated, Any, TypedDict

from mcp.extensions.skills.server import Skills
from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult, TextContent, ToolAnnotations
from openwind_data.adapters.base import (
    CURRENT_RELEVANCE_THRESHOLD_KN,
    GLOBAL_CURRENT_SOURCE,
    TIDE_RANGE_RELEVANCE_THRESHOLD_M,
    ForecastBundle,
    MarineDataAdapter,
    SeaPoint,
    SeaSeries,
)
from openwind_data.adapters.openmeteo import (
    AUTO_FALLBACK_CHAIN,
    AUTO_MODEL,
    OpenMeteoAdapter,
    auto_chain_from,
)
from openwind_data.compute import ComputeGate
from openwind_data.currents.land_mask import LandMask, load_land_mask
from openwind_data.currents.marc_atlas import MarcAtlasRegistry
from openwind_data.currents.narrow_pass import confidence_for_point
from openwind_data.currents.pass_verdict import UnknownCurrent, passes_at
from openwind_data.currents.router import (
    CompositeMarineAdapter,
    answering_source,
    compose_marine_adapter,
    is_tide_only,
)
from openwind_data.currents.shom_c2d_registry import ShomC2dRegistry
from openwind_data.currents.tidal_gaps import (
    UnderestimatedPass,
    known_passes_near,
)
from openwind_data.currents.tide_curve import TideUnknown, tide_ends, tide_fields
from openwind_data.currents.tide_facts import TideCurve
from openwind_data.currents.unknown_zones import UNKNOWN_CURRENT_SOURCE
from openwind_data.routing import (
    BoatPolar,
    get_polar,
    list_archetypes,
    parse_waypoints,
    validate_motor,
    validate_point,
)
from openwind_data.routing import (
    estimate_passage as _estimate_passage,
)
from openwind_data.routing import (
    estimate_passage_windows as _estimate_passage_windows,
)
from openwind_data.routing import (
    score_complexity as _score_complexity,
)
from openwind_data.routing.auto_route.dispatch import RepairPool, parse_repair_mode
from openwind_data.routing.auto_route.repair import Repair, waypoints_json
from openwind_data.routing.custom_polar import (
    POLAR_MAX_TWA_ENTRIES,
    POLAR_MAX_TWS_ENTRIES,
    parse_polar,
)
from openwind_data.routing.geometry import Point, haversine_distance
from openwind_data.routing.land_check import LandFaults, coarse_land_faults, fine_land_faults
from openwind_data.routing.notices import Notice
from openwind_data.sun import night_arrival, night_departure, sun_times
from openwind_data.views import (
    filter_windows_by_target_eta,
    passage_envelope,
    route_points_view,
    sweep_outcome,
    sweep_view,
    window_view,
)
from pydantic import ConfigDict, Field

from .access import HarbourAccess, parse_access, parse_draught
from .check import TIDE_NOTICE, End, check_view, cruise_speed_kn, little_tide
from .dates import (
    check_forecast_window,
    check_target_eta,
    read_departures,
    read_window,
)
from .facts import stream_side
from .guards import guarded, tool_timeout_from_env
from .passage_facts import (
    HOW_TO_READ,
    RouteFacts,
    TripLimits,
    route_facts,
    single_payload,
    tide_matters,
)
from .plan_card import PLAN_CARD_HTML
from .render import (
    DEFAULT_EFFICIENCY,
    WEB_BASE,
    Slots,
    Tracks,
    build_explore_url,
    build_ohmywind_url,
)
from .skill import SKILLS_DIR

logger = logging.getLogger(__name__)

# MCP Apps UI resource URI for plan_passage. The host fetches this resource
# and renders it in a sandboxed iframe (see ``PLAN_CARD_HTML`` for why it
# renders the plan itself rather than iframing ohmywind.fr/plan).
#
# The URI keeps its pre-rebrand ``openwind`` segment on purpose: it is an
# identifier hosts resolve, not display copy, so it moves with the Space and
# module renames rather than with this cosmetic pass.
PLAN_UI_RESOURCE_URI = "ui://openwind/plan-passage"
PLAN_UI_MIME = "text/html;profile=mcp-app"

# The name clients display for this server. Named rather than inlined into the
# MCPServer() call so a test can assert it: the cosmetic rebrand shipped with this
# value still on the old brand, because the sweep that renamed everything else
# matched "OpenWind" and "openwind.fr" and this one is lowercase and bare.
SERVER_NAME = "ohmywind"

# The version clients and directories display. Left unset, the SDK reports
# none (its own before mcp 2: the directories showed 1.27.2). OhMyWind has one
# version for the site and this server, bumped in packages/web/package.json
# only (docs/releases.md); hatchling builds this package under that version,
# so the package metadata is where it is read, never a second copy.
SERVER_VERSION = distribution_version("openwind-mcp-core")

# Sent to the client once, at initialisation, ahead of every tool
# description. It routes a sailor's question to the cheapest tool that
# answers it, and says when to call none: most of what a crew asks needs one
# point forecast, a tidal stream with no request at all, or nothing from this
# server. It says what the tools do and how to fill them, never how to word
# the reply: the MCP directory review holds connector text to that.
SERVER_INSTRUCTIONS = """\
OhMyWind answers sailors' weather, sea and tide questions on European coasts, \
from marine forecasts and tidal atlases. Pick the tool by the question:
- A place rather than a passage (wind at Groix this afternoon, when the \
mistral eases, the thermal breeze, whether the models agree): \
get_marine_forecast.
- When to be at a pass, slack water, high or low water, the tidal \
coefficient: get_tidal_stream. It costs no weather request.
- A trip from A to B (does it go, how long, which departure): check_passage \
first, then plan_passage, comparing departures unless the user pins a time. A \
day out and back is two trips: plan the return as well. The same trip at \
another hour goes straight to plan_passage.
- Two ways to go (north or south of an island, two destinations): one \
plan_passage call with alternatives.
- A cruise of several days (a week out of Biograd, a loop of the islands) is \
not one passage: read the days ahead at the cruising area with one \
get_marine_forecast call, and plan only the next leg.
- How OhMyWind computes: read_me.
check_passage costs no weather request: it gives the tide at both harbours \
and the daylight, and names what to look up and what to ask before computing. \
OhMyWind holds no harbour rule. Where the tide can close a harbour, search the \
web for its sill, gate or lock and pass the rule with its source to \
plan_passage (departure_access, arrival_access); never make one up, and ask \
the user when nothing is found. Ask only what can change the departure, two \
questions at most in one message (draught, night), and not again what the user \
already said: pass it back on every call, the server remembers nothing.
Don't call OhMyWind's tools for questions that are not about weather, sea \
or tide (gear, \
regulations, berths and prices, formalities), nor for typical seasonal weather beyond \
about 16 days (the meltem in July): no forecast reaches that far.
Send every time with the user's UTC offset: the answers come back in that \
offset, so read them as the user's clock, and each departure carries its \
weekday: check it is the day the user named. Take the coordinates of the \
place itself, the pass rather than the nearest town: a few kilometres off a \
pass the stream is a fraction of its strength. Make independent calls in the \
same turn: the stream at a pass and the wind there, the outbound and return \
legs. Durations are under sail alone unless you pass motor_threshold_kn and \
motor_speed_kn: when the user must arrive by a given time (before dark) on a \
boat with an engine, pass 4 and 5.5, a cruiser under 4 kn motors.
The values are model forecasts, not observations of what is blowing right \
now; real-time conditions and warnings come from the official sources (the \
CROSS bulletin on VHF, the national weather service). Reliability falls \
with lead time: AROME up to two days, ICON-EU to five, ECMWF to ten, GFS \
beyond; past five days they show a trend, not a plan.
Reuse a result already in the conversation rather than asking again for the \
same place and dates. Compare departures hour by hour where the tide matters \
at either end, every three hours elsewhere.
End every answer that gives a passage plan with one sentence asking the user \
to study the route on the map before relying on the timings: the route is a \
draft, drawn by an assistant and, when the plan carries route_changes, \
adjusted by an automatic router, and both are weak at drawing a route.
"""

# Usage warning attached to every plan_passage payload, single mode and
# compare-windows alike. The tool hands back an ETA and a 1-5 complexity score
# that a skipper may act on to decide whether to put to sea, so the caveat
# travels with the numbers instead of living in the docs only.
#
# English on purpose: the payload is read by the model, and the field is
# described as a warning intended for the user, in no set language. The French wording
# shown in the web app lives in packages/web/src/plan/SafetyNotice.tsx and the
# English one in the README. All three say the same thing; keep them in sync.
# The route is the model's drawing, and that is where a plan most often goes
# wrong (a detour round the wrong side of an archipelago, a waypoint on a
# plateau of rocks). Said to the user with every plan, next to the map.
ROUTE_NOTICE = (
    "The route was drawn by the assistant, not by OhMyWind. Check it on the map "
    "(headlands, islands, shoals, detours) before relying on the timings. If "
    "anything looks wrong, ask the assistant to redraw it, or move the waypoints "
    "yourself in OhMyWind through the plan link."
)
# Only when the caller passed ``polar``. The plan link carries an archetype
# slug, never a grid (a polar does not fit in a URL), so the web app it opens
# times the archetype: the model has to say so before the user shares it.
# English for the same reason as ROUTE_NOTICE.
POLAR_NOTICE = (
    "Timed with the polar passed in this call. openwind_url cannot carry a "
    "polar: it opens the plan with the archetype {archetype!r}, whose timings "
    "differ. Tell the user before they open or share the link."
)
# The same, when the call named no archetype: the link carries no boat and the
# web app falls back on the one set there (``initialPlanBoat``).
POLAR_NOTICE_NO_ARCHETYPE = (
    "Timed with the polar passed in this call. openwind_url cannot carry a "
    "polar: it opens the plan with the boat set in the web app, whose timings "
    "differ. Tell the user before they open or share the link."
)


# The ``polar`` argument of ``plan_passage``, typed so the tool's schema names
# its three fields. Left as a bare object, a small model had to find the field
# names in the prose of a 14 000-character description: Haiku 4.5 sent
# ``speeds_kn``, ``wind_speeds`` or ``speed_kn`` before it found
# ``boat_speed_kn``, then a matrix with one row per TWA, the way polar tables
# are written (bench of 2026-11-20, two to three refused calls per question).
# Extra keys stay allowed: the REST payload's optional ones
# (``min_upwind_twa_deg``, the motor pair) are still read by ``parse_polar``,
# they are just not advertised here, where the tool has its own arguments for
# them. The docstring is published as the argument's description: keep it to
# what a model needs.
class PolarGrid(TypedDict):
    """The boat's own polar: boat speed for each true wind speed and angle."""

    __pydantic_config__ = ConfigDict(extra="allow")  # type: ignore[misc]

    tws_kn: Annotated[
        list[float],
        Field(description="True wind speeds in knots, strictly ascending, e.g. [6, 10, 14, 20]."),
    ]
    twa_deg: Annotated[
        list[float],
        Field(
            description="True wind angles in degrees, strictly ascending, within 0 to 180, "
            "e.g. [45, 60, 90, 120, 150]."
        ),
    ]
    boat_speed_kn: Annotated[
        list[list[float]],
        Field(
            description="Boat speeds in knots, 0 to 30. One row per tws_kn entry, and in "
            "each row one speed per twa_deg entry: boat_speed_kn[i][j] is the speed at "
            "tws_kn[i] and twa_deg[j]. Polar tables are usually written with one line "
            "per TWA: transpose such a table."
        ),
    ]


# Prototype (route repair): once the server has moved an end or retraced a
# leg, the route has two authors and the notice names both. Neither reads a
# chart, so the user is told to study the route, not to trust either.
ROUTE_NOTICE_ADJUSTED = (
    "The route was drawn by the assistant, then adjusted by OhMyWind's automatic "
    "router (see route_changes). Both are weak at this: neither reads a chart "
    "(depths, rocks, restricted areas), and either can go round the wrong side "
    "of an island or end in the wrong harbour. Study it on the map (headlands, "
    "islands, shoals, detours) before relying on the timings. If anything looks "
    "wrong, ask the assistant to redraw it, or move the waypoints yourself in "
    "OhMyWind through the plan link."
)


def _route_notice(route_changes: list[str]) -> str:
    return ROUTE_NOTICE_ADJUSTED if route_changes else ROUTE_NOTICE


# Last keys of every plan, so the last thing the model reads before it writes
# is what its answer must end with.
END_ANSWER_WITH = (
    "One sentence, in the user's language, asking the user to study the route "
    "on the map before relying on the timings (the substance of route_notice)."
)


def _tide_notice(body: dict[str, Any]) -> dict[str, str]:
    """The warning on water heights, for an answer that gives one."""
    parts = [body, *body.get("windows", ())]
    for other in body.get("alternatives", ()):
        parts += [other, *other.get("windows", ())]
    given = any("departure_tide" in p or "arrival_tide" in p for p in parts)
    return {"tide_notice": TIDE_NOTICE} if given else {}


def _closing(route_changes: list[str], polar_notice: str | None = None) -> dict[str, str]:
    return {
        "route_notice": _route_notice(route_changes),
        **({"polar_notice": polar_notice} if polar_notice else {}),
        "disclaimer": PASSAGE_DISCLAIMER,
        "end_your_answer_with": END_ANSWER_WITH,
    }


PASSAGE_DISCLAIMER = (
    "Decision-support tool, not a navigation instrument. OhMyWind does not "
    "replace the official marine forecast from the national weather service, "
    "up-to-date charts, or the skipper's judgement. Forecast models are "
    "sometimes wrong: the skipper remains responsible for the passage."
)
# Basemap of the widget's route map: OpenStreetMap's standard raster tiles.
# Keyless, and loaded as plain <img>, which is all the host's CSP has to allow
# (img-src, through resourceDomains). The web app's own basemap, OpenFreeMap
# vector tiles drawn by MapLibre, is out of reach here: MapLibre parses tiles
# in a Web Worker, and the MCP Apps CSP has no worker-src to give it. A plan
# loads a few dozen tiles, well within the OSMF tile usage policy, which also
# asks for the attribution the map shows.
OSM_TILE_ORIGIN = "https://tile.openstreetmap.org"
OSM_TILE_URL = OSM_TILE_ORIGIN + "/{z}/{x}/{y}.png"

# unpkg serves the official @modelcontextprotocol/ext-apps SDK bundle that
# implements the ui/initialize -> ui/notifications/initialized handshake and
# the ui/notifications/tool-result listener (same CDN as the official
# qr-server / say-server / threejs-server examples), and Leaflet, which draws
# the route map.
PLAN_UI_RESOURCE_DOMAINS = ["https://unpkg.com", OSM_TILE_ORIGIN]

# What the card draws of each departure, composed by ``facts.card_view``: the
# word under the duration, the water at both ends, the banner. One entry per
# route, the main one first. In ``_meta`` because the model already reads the
# same facts in the payload.
PLAN_UI_FACTS_META_KEY = "ohmywind.fr/facts"

# Routes compared in one plan_passage call besides the main one. Two is the
# question sailors ask ("north or south of the Fromveur", "Ré or Aix"); each
# route costs its own requests, so the cap also bounds the call.
MAX_ALTERNATIVES = 2


def _archetype_lines(indent: str) -> str:
    """The archetypes as one line each, for a tool description."""
    lines = [
        f"{indent}- ``{p.name}``: {p.length_ft} ft ({round(p.length_ft * 0.3048)} m) "
        f"{p.type}, {p.performance_class} "
        f"({', '.join(p.examples[:3])})"
        for p in list_archetypes()
    ]
    lines.append(
        f"{indent}``voile_aviron_16ft`` is an open sail-and-oar dinghy only; a small "
        "cabin cruiser is ``cruiser_20ft``."
    )
    lines.append(
        f"{indent}``imoca`` is an offshore racer (foiling IMOCA 60); its polar is an "
        "estimate of sustained race speeds, so pass ``efficiency`` 0.85 to 1.0 with it."
    )
    return "\n".join(lines)


def _archetype_summary(p: Any) -> dict[str, Any]:
    return {
        "name": p.name,
        "length_ft": p.length_ft,
        "type": p.type,
        "category": p.category,
        "performance_class": p.performance_class,
        "examples": list(p.examples),
    }


# The land rule, said in ``read_me`` and in ``plan_passage``'s description as
# this deployment applies it: the route repair is off unless
# ``OPENWIND_ROUTE_REPAIR`` turns it on, and a model told that a route over
# land gets repaired would stop rounding the headlands itself.
_METHODOLOGY_LAND_FINE = """\
- A land check before any forecast request. Where an OpenStreetMap
  shoreline at about 45 m covers the whole route (France and the coasts
  around it, from Lisbon to Rotterdam and to Naples, the south coast of
  England included), a route with more than about 300 m over land is
  refused; a departure or an arrival within 3 km of open water counts as a
  harbour. Elsewhere the check is coarse: a route whose legs run a couple of
  kilometres over land, or a waypoint inland, is refused (Natural Earth
  10 m, about 1 km, coast widened by 2 km; water a fine current atlas
  resolves counts as sea), and a narrow island or a leg shaving a headland
  passes. The polyline is timed exactly as drawn, and keeping it off the
  coast is still the caller's job. No obstacle check (shoals, marks, traffic
  schemes)."""

_METHODOLOGY_LAND_COARSE = """\
- A coarse land check only: a route whose legs run a couple of
  kilometres over land, or a waypoint inland, is refused before any
  forecast request (Natural Earth 10 m, about 1 km, coast widened by 2 km;
  water a fine current atlas resolves counts as sea). A spit narrower than
  about 4 km or a leg shaving a headland passes: the polyline is timed
  exactly as drawn, and keeping it off the coast is still the caller's job. No obstacle check (shoals, marks, traffic
  schemes)."""

_METHODOLOGY_LAND_REPAIR = """\
- A land check, fine in three areas only: where an OpenStreetMap
  shoreline at about 45 m covers the whole route (Bretagne sud and
  Vendée, Manche ouest and the Channel Islands, Provence from
  Port-Camargue to Le Lavandou), an end ashore within 3 km of the sea is
  moved to the nearest open water and a leg over land is retraced at sea
  (``route_changes`` says so). The retrace avoids the land, nothing else:
  it can pass close to rocks and end off the wrong side of a harbour.
  Elsewhere the check is coarse: a route whose legs run a couple of
  kilometres over land, or a waypoint inland, is refused before any
  forecast request (Natural Earth 10 m, about 1 km, coast widened by 2 km;
  water a fine current atlas resolves counts as sea). A spit narrower than
  about 4 km or a leg shaving a headland passes: the polyline is timed
  exactly as drawn, and keeping it off the coast is still the caller's job. No obstacle check (shoals, marks, traffic
  schemes)."""

# {detour} is ``_PLAN_LAND_DETOUR`` where the server searches a route at sea.
_PLAN_LAND_FINE = """\
This server checks the route against the land before any forecast
request, and refuses one that runs over it, with each leg and
waypoint named.{detour}

Where its fine shoreline (about 45 m) covers the whole route (France
and the coasts around it, from Lisbon to Rotterdam and to Naples),
it sees islands and spits: more than about 300 m over land is
refused. Give the harbours where they are, they count as sea.
Elsewhere the check is coarse (about 1 km): a narrow island, or a
leg that shaves a headland, passes and is timed as drawn, too short,
too fast, and scored on conditions the boat would never meet.

So the route is still yours to draw."""

_PLAN_LAND_DETOUR = """ When
it can, the refusal gives a route at sea: send that one back."""

_PLAN_LAND_COARSE = """\
This server runs a coarse land check before anything else: a leg
that runs a couple of kilometres over land, or a waypoint inland, gets
the call refused before any forecast request, with the leg and the
place named. Redraw it and call again: a route over land is not one
the boat can sail. The shoreline is coarse (about 1 km, the coast widened by
2 km so harbours stay at sea, and any water a fine current atlas
resolves counts as sea): a spit narrower than about 4 km, or a
leg that shaves a headland, passes the check and is timed as drawn,
too short, too fast, and scored on conditions the boat would never
meet.

So the route is still yours to draw."""

_PLAN_LAND_REPAIR = """\
The route is yours to draw, and this server checks it against the
land before any forecast request.

Where its fine shoreline (OpenStreetMap, about 45 m) covers the
whole route, which today is three areas only (Bretagne sud and
Vendée, Manche ouest and the Channel Islands, Provence from
Port-Camargue to Le Lavandou), a route over land is repaired, not
refused: a departure or an arrival ashore within 3 km of the sea is
moved to the nearest open water (not always the harbour), and a leg
that crosses land is retraced at sea, that leg alone. The plan is
computed on the repaired route, ``route_changes`` says what changed,
and a waypoint the server added carries ``"by_server": true``. A
waypoint between the ends that lies ashore is refused, as is an end
further inland or a leg with no passage at sea.

Elsewhere a coarse land check applies: a leg that runs a couple of
kilometres over land, or a waypoint inland, gets the call refused,
with the leg and the place named. Redraw it and call again: a route
over land is not one the boat can sail. That shoreline is coarse
(about 1 km, the coast widened by 2 km so harbours stay at sea, and
any water a fine current atlas resolves counts as sea): a spit
narrower than about 4 km, or a leg that shaves a headland, passes
the check and is timed as drawn, too short, too fast, and scored on
conditions the boat would never meet.

So draw the route at sea anyway."""


def _land_rule(text: str, indent: str) -> str:
    """``text`` indented to sit in place of a ``{land_rule}`` at ``indent``."""
    return textwrap.indent(text, indent).lstrip()


_METHODOLOGY = """\
# OhMyWind calculation method

How `plan_passage` simulates a passage. Defaults below are what the server
uses unless overridden by tool parameters.

## Polar speed model

- 9 ORC-style archetypes (cruiser_20ft / cruiser_25ft / cruiser_30ft /
  cruiser_40ft / cruiser_50ft / racer_cruiser / catamaran_40ft /
  voile_aviron_16ft / imoca). voile_aviron_16ft is an open sail-and-oar
  dinghy of about 5 m (no cabin, centreboard); its polar is an estimate, pure
  sail, oars not modelled. imoca is a foiling IMOCA 60 ocean racer; its
  polar is an estimate of sustained race speeds (no public ORC certificate),
  meant to be used with efficiency 0.85 to 1.0.
- Lookup is bilinear interpolation in (TWS, TWA), clamped at grid edges.
- TWA symmetric on [0, 180] only (no port/starboard distinction).

## Boat speed adjustments

- Efficiency factor (default 0.75): ORC polars are theoretical maxima;
  real cruising loses ~25% (sail trim, comfort margins, helm). Override
  per call: 0.85 racing, 0.65 loaded family cruising, 0.55 heavy seas /
  fouled hull.

- VMG / tacking correction: when route TWA is below the boat's optimal
  upwind angle, the simulator assumes the sailor tacks at the optimal VMG
  angle. The optimum is searched at or above the boat's minimum upwind
  angle (per-archetype, 42-50 deg; override via ``min_upwind_twa_deg`` on
  ``plan_passage``). Effective speed toward destination =
  polar(opt_TWA) * cos(opt_TWA - route_TWA). At dead upwind this reduces
  to polar(opt) * cos(opt) ~= polar / sqrt(2). At route_TWA=20 deg with
  opt=45 deg, the reduction is only cos(25 deg) ~= 0.91 (much less penalty).

- Wave derate: max(0.5, 1 - 0.05 * Hs^1.75 * cos^2(TWA/2)), at the angle
  the boat sails (its VMG angle when tacking). A head sea slows the boat,
  a following sea barely does; the sea state also feeds the warnings.

- Currents: SOG = STW + (current projected on bearing). Projection uses
  the oceanographic "going to" convention. Cascade source priority:
  MARC PREVIMER atlases (Ifremer, 250 m on critical Atlantic passes;
  700 m on the Manche / Bay of Biscay shelf; 2 km on the North-East
  Atlantic, confined to the waters PREVIMER validated: Bay of Biscay,
  Channel and Celtic Sea, never the North Sea); BSH Stroemungsvorhersagen
  (German Bight 926 m, Elbe 90 m, CC BY 4.0, analysed from a few days of
  forecasts, so S2 and N2 are inferred); Copernicus Marine regional
  models analysed over one year of hourly currents (NWS 1.5 km from the
  Channel to Shetland and Ireland, IBI 3 km for Iberia, Morocco and the
  Canaries, MED 4.2 km for the Mediterranean straits, confined to the
  Mediterranean, and never in
  the Strait of Gibraltar and its eastern approach, where the
  tide alone would miss the Atlantic inflow) when the waypoint falls
  inside a covered emprise; otherwise the tide of the global model
  (Copernicus SMOC, 8 km, tides from FES2014). Norway and
  Iceland answer from SMOC: atlases exist for both, but they are out of
  the French-coast scope and the Norwegian one erased the coastal current.
  Priority between atlases is explicit in their metadata (rank, then
  resolution): a validated atlas (MARC, BSH) beats a Copernicus one. An
  open-sea atlas (rank 0 basin or 1 shelf: ATLNE, MANGA, BSH 926 m,
  Copernicus) answers only where its spring tidal current reaches 0.2 kt,
  1 kt for those that face the ocean or the Mediterranean (ATLNE, IBI,
  MED), scored against coastal radars:
  below, the global model's own tide is enough. Coastal and pass atlases
  keep every cell.
- The rest of the current is added to that tide, the same way everywhere:
  current = tide + A x general current + B x wave drift. The wave drift
  is SMOC's; the general current is that of the model the buoys prefer in
  each sea: Copernicus MED (4.2 km) in the Mediterranean, SMOC elsewhere.
  A and B change smoothly inside a sea, fitted on 287 surface drifting
  buoys in European waters: about 0.5 to 0.8 and 0.3 to 0.8 offshore, looser by the
  coasts, with B near zero in the Mediterranean; the tide is never altered. The two parts fade out near the shore
  and are zero in enclosed water (Rade de Brest, Golfe du Morbihan), which
  the 8 km grid does not see. They cover European waters, nine days ahead:
  beyond, the tide alone where an atlas answers, and SMOC's total read
  through Open-Meteo elsewhere.
  Each leg surfaces a ``current_source`` field so the caller knows which
  product applied (e.g. ``marc_finis_250m``, ``bsh_db_926m``,
  ``cmems_nws_1500m``, ``openmeteo_smoc``, ``unknown``).
  It names the source of the tide. Even the MARC atlases do not replace a SHOM tide
  atlas or paper chart for fine navigation in a narrow pass.

- Current confidence (``current_confidence`` per leg): qualitative tag
  derived from the data source. ``"high"`` on SHOM Atlas C2D and on any
  atlas at 1 km or finer (MARC 250 m and 700 m, BSH 90 m and 926 m);
  ``"medium"`` on atlases coarser than 1 km (MARC ATLNE 2 km, Copernicus
  1.5 to 4.2 km) and on Open-Meteo SMOC (8 km global product); ``None``
  when no current is given.

- Unknown current (``current_source: "unknown"``, speed and direction
  ``None``): we say we do not know rather than quote a number nobody
  should trust. Three cases. A documented zone where no source describes the
  real stream (the Rance above its tidal power plant, whose basin follows
  EDF's operating orders, not the tide); a leg passing within 3 km of a
  known pass its source cannot see (a fine atlas measured blind there, or
  any coarse source at a pass no fine source serves); and the mile around a
  pass whose current the source holds at less than a quarter (the Étel bar:
  0.1 kt where 6 run). No current is counted there, and a
  ``currents.unknown`` notice names the places once per passage, with the
  published spring stream when it was compared ("Barre d'Étel 6 kt"): quote
  it, and send the sailor to local tables or sailing directions. The tide
  height there is still good. A fourth case has no name: dead water in a
  coastal atlas (a river beyond the tidal model, such as the Seine above
  Tancarville, a basin, a lock), where the atlas holds a zero current; it
  is withheld the same way and raises ``currents.unknown_water`` with the
  number of legs.
- A ``currents.underestimated`` notice names the passes crossed with a value
  known to be far too weak, and the published spring stream: quote it.
  Where nothing was compared, the source is trusted and no notice is raised.

- Minimum boat speed / SOG: 0.5 kn floor to avoid blow-up in extreme
  stalls or strongly opposing currents.

## Timing

- Single-pass approximation: a 6 kn heuristic estimates segment mid-times,
  then real polar speeds are computed at each mid-time's actual wind. No
  convergence iteration. Bias bounded by Mediterranean wind correlation.
- Routes split into ~10 nm sub-segments by default for weather sampling.

## Compare-windows mode

`plan_passage` accepts an optional `latest_departure` that turns the call
into a window comparison: it walks N hourly departures over the same route
and returns one entry per window. Weather is fetched once (cache prewarm),
simulations are in-memory. Hard cap: 14 d x 24 h = 336 windows. The LLM
picks qualitatively (no server-side ranking).

## Regional defaults

- Wind model: AROME 1.3 km (<= 48 h horizon, captures thermals and
  local winds, covers French Atlantic + Mediterranean). Auto-falls back
  to ICON-EU (<= 5 d) -> ECMWF IFS 0.25 deg (<= 10 d) -> GFS (<= 16 d).
- Wave / current / tide model: Open-Meteo Marine (Hs / period / direction,
  ocean current velocity + direction, sea level height MSL).
- Surfacing thresholds: currents reported when >= 0.3 kt; tide range
  reported when >= 0.5 m. Below these, the data is omitted as noise.
- Mediterranean: tides typically < 40 cm and currents typically below
  0.3 kt, so most legs surface only wind + waves.
- Atlantic: tidal range exceeds 10 m on the Manche; tidal currents
  exceed 5 kt in narrow passes, so these become first-class signals.

## Sea state

The sea is binned on the significant wave height Hs, on the edges of the
Douglas scale the marine bulletins use: level 1 under 0.5 m ("plate"),
2 under 1.25 m ("peu agitee"), 3 under 2.5 m ("formee"), 4 under 4 m
("forte"), 5 from 4 m ("tres forte"). From level 3 the sea raises a
warning ("Mer formee", "Mer forte", "Mer tres forte"). The words are
the bulletin's, except level 3: "formee", the sailors' word, where a
bulletin says "agitee".

Every segment carries the verdict: ``sea_level`` (1 to 5, null without
sea data) and ``sea_flag`` ("wind_against_current", "chop_short",
"chop_following" or null, see below). Read them rather than deciding
again from Hs and the period.

## Wind-against-current

When current >= 1.5 kt and the wind setting (twd + 180 deg) is opposed
to the current setting by more than 120 deg, the leg is flagged ("mer
hachee probable") and the overall complexity level is bumped by +1
(capped at 5). Mirrors nautical practice: chop builds when wind blows
into a contrary tide.

## Short-period chop ("clapot")

Independently of currents, a steep wind sea is flagged when the
steepness proxy Hs / Tp^2 exceeds 0.05 on a segment with Hs >= 0.8 m
(e.g. Hs 1.0 m at Tp 4.5 s). This catches short fetch-built chop in
fresh breeze even without contrary current, typical of a Mistral or
Tramontane lee shore. Bump and warning mirror the wind-against-current
case; the +1 bump is shared, so a passage with both signals does not
jump +2.

When *every* triggering segment is on a running angle (|TWA| >= 120°,
sea coming from behind), the warning becomes "Clapot suiveur" and the
+1 bump is skipped. The boat surfs with the wave rather than slamming
into it; broaching and accidental gybe risks remain, hence the warning,
but the underlying complexity is unchanged.

## What is NOT modelled (V1)

- No automatic routing optimisation (LLM + human choose).
- No coastal acceleration zones (caller adds intermediate waypoints).
{land_rule}
- No port/starboard polar asymmetry, no spinnaker-specific curves.
- No hull condition modelling beyond the `efficiency` knob.

## Data attributions

- Wind, waves, sea level and global currents: Weather data by
  Open-Meteo.com (https://open-meteo.com/, CC BY 4.0). AROME by
  Meteo-France. Marine data generated using E.U. Copernicus Marine
  Service Information, https://doi.org/10.48670/moi-00016 and
  https://doi.org/10.48670/moi-00017.
- Tidal streams, French coasts: SHOM Atlas C2D, 2005 edition (Licence
  Ouverte 2.0). Model output, not to be used for navigation.
- High-resolution French tide / current atlases: PREVIMER MARC project
  (Ifremer + SHOM cofinancement EU). Cite when republishing predictions
  derived from MARC: Pineau-Guillou Lucia (2013), "PREVIMER -
  Validation des atlas de composantes harmoniques de hauteurs et
  courants de maree", Rapport Ifremer, 89 p.
  http://archimer.ifremer.fr/doc/00157/26801/
- Tidal streams, German Bight and Elbe: Data provided by Bundesamt für
  Seeschifffahrt und Hydrographie (BSH), CC BY 4.0
  (https://creativecommons.org/licenses/by/4.0/).
- Tidal streams, British Isles, Iberia and Mediterranean: Generated using
  E.U. Copernicus Marine Service Information,
  https://doi.org/10.48670/moi-00054, https://doi.org/10.48670/moi-00027
  and https://doi.org/10.48670/mds-00359.
- The tidal streams are modified by OhMyWind: our own tidal analysis, to
  which a share of the general current and wave drift of Copernicus
  models is added (Generated using E.U. Copernicus Marine Service
  Information, https://doi.org/10.48670/moi-00016 and, in the
  Mediterranean, https://doi.org/10.48670/mds-00359).
- Shoreline of the route repair: © OpenStreetMap contributors, ODbL 1.0
  (https://www.openstreetmap.org/copyright).

## Licence and trademark

The OhMyWind source code is licensed under the AGPL-3.0-or-later. Forks
and redistribution stay free; a modified instance served over the
network must publish its source. Two things the AGPL grant does not
cover: the name "OhMyWind", filed as a trademark at the INPI (the
French industrial property office), and the visual identity (logo,
icons), which stays under copyright. Forks are welcome under their own
name and icons. Policy:
https://github.com/qdonnars/ohmywind/blob/main/TRADEMARK.md
"""


def _window_with_link(
    report: Any,
    score: Any,
    waypoints_raw: list[dict[str, float]],
    *,
    tz: tzinfo | None,
    **settings: Any,
) -> dict[str, Any]:
    """A sweep row, plus the deep-link only this shell can build.

    Appended after the shared fields rather than woven in: the key order is
    what the goldens record, on both shells. The link carries the settings
    the window was computed with, so the site recomputes this one, and its
    departure in the caller's offset, like the one they sent.
    """
    window = window_view(report, score)
    window["openwind_url"] = build_ohmywind_url(
        waypoints_raw,
        report.departure_time.astimezone(tz).isoformat(),
        report.archetype,
        **settings,
    )
    return window


def _route_view(points: list[Any], added: Sequence[int] = ()) -> list[dict[str, Any]]:
    """The route planned, for the widget's map.

    The segments already carry coordinates, but they are the 10 nm
    subdivisions of the route; the map marks the model's own waypoints, the
    points a user would correct. Once per payload, never per sweep window:
    every window sails the same line. A waypoint the server added when it
    retraced a leg over land carries ``"by_server": true``: the same view as
    the REST API's ``repaired_route``, so both draw the same points.
    """
    return route_points_view(points, added)


TideEnds = tuple[TideCurve | None, TideCurve | None]


def _known(curves: tuple[TideCurve | TideUnknown, TideCurve | TideUnknown]) -> TideEnds:
    """The curves alone: for the facts, an unknown height is no height, whatever the reason."""
    start, end = (None if isinstance(c, TideUnknown) else c for c in curves)
    return start, end


# Beside the step of a sweep wider than an hour, for the assistant to weigh.
STEP_NOTE = (
    "marnage de 2 m ou plus au départ ou à l'arrivée : la hauteur d'eau change beaucoup "
    "entre deux départs de ce pas"
)


def _facts_of_sweep(
    reports: list[Any],
    windows: list[dict[str, Any]],
    route: list[Point],
    curves: TideEnds,
    limits: TripLimits,
    dep: datetime,
) -> RouteFacts:
    """The facts of the windows kept, matched to their report by departure."""
    by_departure = {r.departure_time.isoformat(): r for r in reports}
    return route_facts(
        [by_departure[w["departure"]] for w in windows],
        [{**w, "level": w["complexity"]["level"]} for w in windows],
        route,
        curves=curves,
        limits=limits,
        first_departure=dep,
    )


async def _sweep_one_route(
    route_pts: list[Point],
    route_raw: list[dict[str, float]],
    *,
    dep: datetime,
    latest_dep: datetime,
    archetype: str,
    sweep_interval_hours: int,
    efficiency: float,
    segment_length_nm: float,
    adapter: MarineDataAdapter,
    model: str,
    polar_override: BoatPolar | None,
    max_hs_m: float | None,
    target_eta: str | None,
    link_settings: dict[str, Any],
) -> tuple[list[Any], list[dict[str, Any]], int, list[Notice], TideEnds]:
    """One route's compare-windows sweep: reports, window rows, interval, notices, tides.

    The main route and each alternative go through here, so a variant is
    swept exactly as the route it is compared with.
    """
    reports = await _estimate_passage_windows(
        route_pts,
        dep,
        latest_dep,
        archetype,
        sweep_interval_hours=sweep_interval_hours,
        efficiency=efficiency,
        segment_length_nm=segment_length_nm,
        adapter=adapter,
        model=model,
        polar_override=polar_override,
    )
    windows = [
        _window_with_link(
            r,
            _score_complexity(r, max_hs_m=max_hs_m),
            route_raw,
            tz=dep.tzinfo,
            **link_settings,
        )
        for r in reports
    ]
    # What the sweep actually did rather than what was asked for: the step the
    # engine kept, and the departures no forecast reaches.
    effective_interval, meta_notices = sweep_outcome(reports, dep, latest_dep, sweep_interval_hours)
    if target_eta is not None:
        windows, unmatched = filter_windows_by_target_eta(
            windows, datetime.fromisoformat(target_eta), target_eta
        )
        if unmatched is not None:
            meta_notices.append(unmatched)
    curves: TideEnds = (None, None)
    if reports:
        found = tide_ends(
            adapter,
            route_pts,
            min(r.departure_time for r in reports),
            max(r.arrival_time for r in reports),
        )
        curves = _known(found)
        for w in windows:
            w.update(
                tide_fields(
                    adapter,
                    found,
                    datetime.fromisoformat(w["departure"]),
                    datetime.fromisoformat(w["arrival"]),
                    dep.tzinfo,
                )
            )
    return reports, windows, effective_interval, meta_notices, curves


# ``OPENWIND_LAND_CHECK``: how far ``plan_passage`` looks for land under a
# route, and the way back if the server suffers from it (set it on the
# deployment and restart). ``detour`` (the default): the fine shoreline where
# it holds the route, a few milliseconds, and a refusal that carries a route
# at sea, searched in the repair worker (a second of processor, about 100 MB
# held once it has started). ``fine``: the same check, no search. ``coarse``:
# the 1 km mask alone, which does not see an island narrower than 4 km.
# Not ``OPENWIND_ROUTE_REPAIR``, which plans another route than the one sent.
LAND_CHECK_ENV = "OPENWIND_LAND_CHECK"
LAND_CHECKS = ("detour", "fine", "coarse")


def _land_check_from_env() -> str:
    raw = os.environ.get(LAND_CHECK_ENV, "").strip().lower()
    if raw and raw not in LAND_CHECKS:
        logger.warning("%s=%r is not one of %s", LAND_CHECK_ENV, raw, "|".join(LAND_CHECKS))
    return raw if raw in LAND_CHECKS else LAND_CHECKS[0]


def _name_faults(pts: list[Point], faults: LandFaults) -> list[str]:
    """Each waypoint and leg on land. Counted from 1, as the model reads its own list."""
    said = []
    for w in faults.ashore:
        p = pts[w.index]
        text = f"waypoint {w.index + 1} ({p.lat:.3f}, {p.lon:.3f}) is inland"
        if w.sea is not None and w.distance_m is not None:
            text += (
                f" (the nearest open water is at {w.sea.lat:.4f}, {w.sea.lon:.4f}, "
                f"{w.distance_m:.0f} m away)"
            )
        said.append(text)
    said += [
        f"leg {c.leg + 1} (waypoint {c.leg + 1} to {c.leg + 2}) runs about "
        f"{c.land_nm:g} nm over land from {c.lat:.3f}, {c.lon:.3f}"
        for c in faults.crossings
    ]
    return said


def _land_refusal(
    routes: list[tuple[str | None, list[Point]]],
    faults: Sequence[LandFaults | None],
    detours: Sequence[list[Point] | None],
) -> str | None:
    """Why a route has to be redrawn before anything is computed, or None.

    Checked before the first forecast request: a leg across the Cotentin
    used to come back as a quiet 11 h 40 passage, scored on wind over
    fields, and the user found the error on the map. A route is named only
    when there are several. ``detours`` holds, route by route, the route at
    sea the server found in place of the one refused.
    """
    found: list[str] = []
    ready: list[str] = []
    redraw = False
    for (label, pts), fault, detour in zip(routes, faults, detours, strict=True):
        if not fault:
            continue
        prefix = f'route "{label}": ' if label else ""
        found += [prefix + text for text in _name_faults(pts, fault)]
        if detour is None:
            redraw = True
            continue
        dropped = [str(w.index + 1) for w in fault.ashore]
        without = (
            f" (without waypoint {', '.join(dropped)}: put back in open water a stop the user wants)"
            if dropped
            else ""
        )
        ready.append(
            f" {prefix[:1].upper() + prefix[1:]}{'a' if prefix else 'A'} route at sea is "
            f"ready{without}, send it as waypoints: " + waypoints_json(detour) + "."
        )
    if not found:
        return None
    text = "This route crosses land, so no forecast was requested: " + "; ".join(found) + "."
    if ready:
        text += (
            "".join(ready) + " It clears the land, not the rocks and shoals: "
            "the user still has to study it on the map."
        )
    if redraw:
        text += (
            " Redraw it at sea: keep the first and last waypoints where the user leaves "
            "and arrives (a harbour is at sea for this check) and add waypoints between "
            "them to go round the headland, peninsula or island each leg cuts, then call "
            "plan_passage again."
        )
    return text + (
        " A route over land is not one the boat can sail; never move "
        "the departure or the arrival to get past this check."
    )


async def _detour(pool: RepairPool, pts: list[Point], faults: LandFaults) -> list[Point] | None:
    """The route at sea to hand back with a refusal, None when the search gives none.

    Searched without the waypoints ashore, which the repair refuses. None
    too when the worker is busy or late (``RepairPool.repair``): the refusal
    then goes out with the legs to redraw. Never raises, an answer without a
    route is still the right answer.
    """
    dropped = {w.index for w in faults.ashore}
    if not faults.fine or dropped & {0, len(pts) - 1}:
        return None
    try:
        rep = await pool.repair([p for i, p in enumerate(pts) if i not in dropped])
    except Exception:
        logger.exception("no route at sea to hand back")
        return None
    return rep.points if rep is not None and rep.refusal is None else None


def _land_gate(
    routes: list[tuple[str | None, list[Point]]],
    faults: Sequence[LandFaults | None],
    repairs: Sequence[Repair | None],
    mode: str,
    detours: Sequence[list[Point] | None] | None = None,
) -> tuple[list[list[Point]], list[list[int]], list[str]]:
    """The routes to plan, the server's waypoints in each and what it changed.

    ``repairs`` holds, route by route, what ``RepairPool.repair`` returned
    (None where no fine shoreline grid holds the route, and for every route
    in ``off`` mode). ``mode`` is ``OPENWIND_ROUTE_REPAIR``. ``off``: a route
    over land (``faults``) is refused (``_land_refusal``), with the route at
    sea found in its place if any (``detours``). ``compute``: a repaired
    route is planned in place of the one sent. ``suggest``: repaired the same
    way, but a route with a leg retraced is refused with the repaired
    waypoints, for the caller to send back. A route that came back unrepaired
    is checked as in ``off``. Raises ValueError on a refusal.
    """
    out: list[list[Point]] = []
    added: list[list[int]] = []
    changes: list[str] = []
    refusals: list[str] = []
    checked: list[LandFaults | None] = []
    for (label, pts), rep, fault in zip(routes, repairs, faults, strict=True):
        prefix = f'Route "{label}": ' if label else ""
        checked.append(fault if rep is None else None)
        if rep is None:
            out.append(pts)
            added.append([])
        elif rep.refusal:
            refusals.append(prefix + rep.refusal)
        elif mode == "suggest" and rep.retraced:
            refusals.append(
                prefix
                + "This route crosses land, so no forecast was requested. "
                + " ".join(rep.changes)
                + " Send this route as waypoints to plan it: "
                + waypoints_json(rep.points)
                + "."
            )
        else:
            out.append(rep.points)
            added.append(rep.added)
            changes += [prefix + c for c in rep.changes]
    refusal = _land_refusal(routes, checked, detours or [None] * len(routes))
    if refusal or refusals:
        raise ValueError(" ".join([*refusals, *([refusal] if refusal else [])]))
    return out, added, changes


def _parse_alternatives(raw: Any) -> list[tuple[str, list[Point]]]:
    """The alternative routes of a plan_passage call, labelled and parsed.

    Same wording on a bad route as the main one (``parse_waypoints``), so
    the model reads one kind of error whichever route it drew wrong.
    """
    if not raw:
        return []
    if not isinstance(raw, list) or len(raw) > MAX_ALTERNATIVES:
        raise ValueError(f"alternatives: a list of at most {MAX_ALTERNATIVES} routes")
    out: list[tuple[str, list[Point]]] = []
    for k, alt in enumerate(raw):
        if not isinstance(alt, dict) or "waypoints" not in alt:
            raise ValueError("alternatives: each route needs a 'waypoints' list")
        label = str(alt.get("label") or f"Variante {chr(ord('B') + k)}").strip()[:40]
        out.append((label, parse_waypoints(alt["waypoints"])))
    return out


def _now() -> datetime:
    """The present, one name for the tests and the evaluation to set."""
    return datetime.now(UTC)


def _auto_forecast_models(start: datetime, end: datetime) -> list[str]:
    """The models for a point forecast when the caller names none.

    The first model that reaches the start of the window, so AROME wherever
    it can answer, and the first one that reaches its end when the window
    outruns it: a window from now to day 5 gets AROME's detail for two days
    and ICON-EU after, for one more request instead of three days of nulls.
    """
    first = auto_chain_from(start)[0]
    last = auto_chain_from(end)[0]
    return [first] if first == last else [first, last]


# The names the model reaches for when it compares models. Open-Meteo answers
# a 400 to "gfs" or "arome"; one alias table saves the round trip an error
# costs, and an unknown name fails here, before any request.
MODEL_ALIASES: dict[str, str] = {
    "arome": "meteofrance_arome_france",
    "meteofrance_arome": "meteofrance_arome_france",
    "icon": "icon_eu",
    "icon-eu": "icon_eu",
    "ecmwf": "ecmwf_ifs025",
    "ifs": "ecmwf_ifs025",
    "ecmwf_ifs": "ecmwf_ifs025",
    "gfs": "gfs_seamless",
    "noaa_gfs": "gfs_seamless",
    "gfs_global": "gfs_seamless",
}


def _resolve_model(name: str) -> str:
    """A model name as Open-Meteo knows it, from the name or a common alias."""
    key = name.strip().lower()
    if key == AUTO_MODEL:
        return AUTO_MODEL
    model = MODEL_ALIASES.get(key, key)
    if model not in AUTO_FALLBACK_CHAIN:
        raise ValueError(
            f"unknown model {name!r}: use arome, icon_eu, ecmwf or gfs, "
            "or leave it unset for the automatic choice"
        )
    return model


def _table(columns: list[str], rows: list[list[Any]]) -> dict[str, Any]:
    """A series as a header and its rows.

    A list of objects repeats every key on every hour: two days of hourly
    wind read as 6,000 characters, half of them key names. The header says
    them once.
    """
    return {"columns": columns, "rows": rows}


_ISO_INSTANT = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2}(\.\d+)?)?(Z|[+-]\d{2}:\d{2})$")


def _in_zone(obj: Any, tz: tzinfo | None) -> Any:
    """Every instant of a payload in the caller's UTC offset, to the minute.

    The engine works in UTC. A small model read "09:00:00+00:00" as nine in
    the morning for a user two hours ahead, and sent the family out at the
    wrong time; the offset the caller sent is the user's clock, so the
    answer speaks it. Deep links keep their own encoding: they are URLs, not
    instants.
    """
    if isinstance(obj, dict):
        return {k: _in_zone(v, tz) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_in_zone(v, tz) for v in obj]
    if isinstance(obj, str) and _ISO_INSTANT.match(obj):
        instant = datetime.fromisoformat(obj)
        if tz is not None and instant.tzinfo is not None:
            instant = instant.astimezone(tz)
        return instant.isoformat(timespec="minutes")
    return obj


# A warning about the route or the forecast rather than the departure: the same
# line on every window of a sweep. Said once, in ``meta_warnings``.
_ROUTE_LEVEL_NOTICES = ("passage.long_route", "passage.outdated_forecast")


# "Vent contre courant : ..." is written from the wind. The facts say the same
# sea from the boat, and side by side the two were read as a foul stream.
_TOLD_FROM_THE_WIND = "complexity.current"


def _told_from_the_boat(complexity: dict[str, Any]) -> dict[str, Any]:
    """The difficulty without its sentence written from the wind (the facts have it)."""
    out = dict(complexity)
    out["rationale"] = out["rationale"].replace("vent contre courant", "mer hachée")
    if "warnings" in out:
        out["warnings"] = [w for w in out["warnings"] if w.get("code") != _TOLD_FROM_THE_WIND]
    return out


# The engine writes "vent faible : vitesse mini 2.8 kn". Under the word wind,
# assistants read the boat's speed as a wind of 2.8 kn.
_SLOWEST = re.compile(r"vitesse mini (\S+) kn")


def _boat_speed_named(warnings: Sequence[str]) -> list[str]:
    """The warnings, with the boat's slowest speed said to be the boat's."""
    return [_SLOWEST.sub(r"le bateau avance à \1 kn au plus lent", w) for w in warnings]


def _model_passage(report: Any, score: Any) -> dict[str, Any]:
    """One passage as the model reads it: each leg says whose side the stream is on.

    The middle of the leg and its strongest value each carry their own side:
    over a leg of hours the stream can turn, foul in the middle and fair at
    its peak, and one side for both would be wrong for one of them.
    """
    out = passage_envelope(report, score)
    legs = []
    for leg in out["passage"]["segments"]:
        sides = {}
        for speed_key, to_key, side_key in (
            ("current_speed_kn", "current_direction_to_deg", "current_side"),
            ("current_max_kn", "current_max_direction_to_deg", "current_max_side"),
        ):
            speed, sets_to = leg[speed_key], leg[to_key]
            if speed is None or sets_to is None or speed < CURRENT_RELEVANCE_THRESHOLD_KN:
                continue
            sides[side_key] = stream_side(sets_to, leg["bearing_deg"])
        legs.append(leg | sides)
    return {
        "passage": out["passage"]
        | {"segments": legs, "warnings": _boat_speed_named(out["passage"].get("warnings", []))},
        "complexity": _told_from_the_boat(out["complexity"]),
    }


def _model_windows(
    windows: list[dict[str, Any]], route_notes: list[str], tz: tzinfo | None
) -> list[dict[str, Any]]:
    """The sweep rows as the model reads them.

    The coded ``notices`` repeat each ``warnings`` line for a client that
    composes its own wording; a model translates the line itself, so the codes
    only sort the lines here, difficulty first, and go. The ``weekday`` spares
    a small model the calendar sum that announced a Monday departure as a
    Saturday one.
    """
    # As a rule the same on every departure, but a late one can be alone past the
    # end of the general current's forecast.
    everywhere = (
        set.intersection(
            *(
                {
                    n["message"]
                    for n in w.get("notices") or []
                    if n.get("code") == "currents.tide_only"
                }
                for w in windows
            )
        )
        if windows
        else set()
    )
    out = []
    for w in windows:
        w = dict(w)
        notices = w.pop("notices", None) or []
        warnings = w.get("warnings") or []
        if len(notices) == len(warnings):
            hard, soft = [], []
            for n in notices:
                code = str(n.get("code"))
                if code == _TOLD_FROM_THE_WIND:
                    continue
                if code in _ROUTE_LEVEL_NOTICES or n["message"] in everywhere:
                    if n["message"] not in route_notes:
                        route_notes.append(n["message"])
                elif code.startswith("complexity."):
                    hard.append(n["message"])
                else:
                    soft.append(n["message"])
            w["warnings"] = _boat_speed_named(hard + soft)
        w["complexity"] = _told_from_the_boat(w["complexity"])
        departure = datetime.fromisoformat(w["departure"])
        if tz is not None:
            departure = departure.astimezone(tz)
        out.append({"departure": w.pop("departure"), "weekday": departure.strftime("%a")} | w)
    return out


def _drop_notices(obj: Any) -> Any:
    """The payload without its coded copies of the warnings (see ``_model_windows``)."""
    if isinstance(obj, dict):
        return {k: _drop_notices(v) for k, v in obj.items() if k not in ("notices", "meta_notices")}
    if isinstance(obj, list):
        return [_drop_notices(v) for v in obj]
    return obj


_COMPASS = (
    "north north-north-east north-east east-north-east east east-south-east south-east "
    "south-south-east south south-south-west south-west west-south-west west west-north-west "
    "north-west north-north-west"
).split()
# No step of a period flows further than this from the direction it is given.
_SAME_WAY_DEG = 60.0


# Sent when no heading was given. With the right table written, an assistant
# still added "so the best window is", for a way nobody had named, and that
# sentence is where it got the stream backwards.
_WHICH_WAY = (
    "No heading was given. Say which periods carry the user one way and which the other, copied "
    "from periods, and ask which way they are going. Do not name a best hour before they answer."
)


def _compass(deg: float) -> str:
    return _COMPASS[round(deg / 22.5) % 16]


def _mean_direction(steps: Sequence[tuple[datetime, float, float]]) -> float:
    """The way these steps flow together, the strong ones weighing more."""
    east = math.fsum(v * math.sin(math.radians(d)) for _, v, d in steps)
    north = math.fsum(v * math.cos(math.radians(d)) for _, v, d in steps)
    return math.degrees(math.atan2(east, north)) % 360


def _one_way(steps: Sequence[tuple[datetime, float, float]]) -> bool:
    mean = _mean_direction(steps)
    return all(abs((d - mean + 180) % 360 - 180) <= _SAME_WAY_DEG for _, _, d in steps)


def _stream_periods(
    times: Sequence[datetime], speeds: Sequence[float | None], dirs: Sequence[float | None]
) -> list[dict[str, Any]]:
    """The stream told as periods: from when to when, which way, for whom.

    A model given hours of slack and degrees works out the rest by itself, and
    gets it backwards: at the Fromveur it wrote the right table, then sent the
    boat off at the opposite turn. So each period says which heading it
    carries and which it slows. A stream that rotates without stopping is cut
    so that every step stays within ``_SAME_WAY_DEG`` of its period.
    """
    periods: list[list[tuple[datetime, float, float]]] = []
    running = False
    for t, speed, to in zip(times, speeds, dirs, strict=True):
        if speed is None or to is None or speed < CURRENT_RELEVANCE_THRESHOLD_KN:
            running = False
            continue
        step = (t, speed, to)
        if running and _one_way([*periods[-1], step]):
            periods[-1].append(step)
        else:
            periods.append([step])
        running = True
    out = []
    for steps in periods:
        # A single step is the edge of the window or the turn itself.
        if len(steps) < 2:
            continue
        to = _mean_direction(steps)
        peak_at, peak, _ = max(steps, key=lambda s: s[1])
        out.append(
            {
                "start": steps[0][0].isoformat(),
                "end": steps[-1][0].isoformat(),
                "flows_to": _compass(to),
                "carries_boats_heading": _compass(to),
                "slows_boats_heading": _compass(to + 180),
                "peak_kn": round(peak, 2),
                "peak_at": peak_at.isoformat(),
            }
        )
    return out


# Said where no source answers at all: a documented zone, the dead water of an atlas.
_NO_SOURCE = (
    "unknown current: no source describes the real stream in this water (behind a dam or a "
    "lock, or a river beyond the tidal models)"
)


def _unknown_text(u: UnknownCurrent) -> str:
    """Why no current is given beside a pass, and the one figure there is to give."""
    nm = u.distance_km / 1.852
    off = f" ({nm:.1f} nm from this point)" if nm >= 0.1 else ""
    why = (
        "The source here holds less than a quarter of the real stream, so its value is withheld"
        if u.reason == "too_weak"
        else "No source here sees this pass, so no value is given"
    )
    published = (
        f"the published spring stream reaches {u.max_spring_kt:g} kt"
        if u.max_spring_kt
        else "no spring stream is published for it"
    )
    return (
        f"{u.zone}{off}: unknown current. {why}; {published}. "
        "Send the sailor to local tables or sailing directions"
    )


TIDE_ONLY = (
    "The tide alone: the general current and the wave drift, a few tenths of a knot, are not "
    "available at the moment."
)
OUTDATED_FORECAST = (
    "The weather service is not answering: this is the last forecast received, at "
    "requested_at. Tell the user its time, and that a newer one will come later."
)


def _too_low_text(p: UnderestimatedPass) -> str:
    """Beside a value served although it is known to be too low."""
    return (
        f"{p.zone}: the source here holds about {p.ratio:.0%} of the published spring "
        f"stream, {p.max_spring_kt:g} kt; the real stream is stronger than these values"
    )


def _material_current_and_tide(
    adapter: MarineDataAdapter, lat: float, lon: float, points: Any
) -> dict[str, Any]:
    """The current and the tide at a point, only where they matter.

    Same rule as everywhere else in OhMyWind: a current under 0.3 kt or a
    tidal range under 0.5 m is noise, which covers most of the
    Mediterranean. The values are those the composite adapter already put on
    the sea series (an atlas where one covers the point, Open-Meteo Marine
    otherwise): no extra request. A current withheld is said, not left out:
    its absence would read as slack water. So is one known to be too low,
    however weak it reads.
    """
    out: dict[str, Any] = {}
    currents = [p for p in points if p.current_speed_kn is not None]
    source = next((p.current_source for p in points if p.current_source), None)
    withheld = source == UNKNOWN_CURRENT_SOURCE
    verdict = passes_at(lat, lon, answering_source(adapter, lat, lon) if withheld else source)
    low = verdict.underestimated
    if verdict.unknown is not None:
        out["current_unknown"] = _unknown_text(verdict.unknown)
        currents = []
    elif withheld:
        out["current_unknown"] = _NO_SOURCE
    if currents and (
        low is not None
        or max(p.current_speed_kn for p in currents) >= CURRENT_RELEVANCE_THRESHOLD_KN
    ):
        out["current"] = {
            "source": next((p.current_source for p in currents if p.current_source), None),
            **({"warning": _too_low_text(low)} if low is not None else {}),
            **({"note": TIDE_ONLY} if is_tide_only(adapter, lat, lon, points[0].time) else {}),
            "periods": _stream_periods(
                [p.time for p in currents],
                [p.current_speed_kn for p in currents],
                [p.current_direction_to_deg for p in currents],
            ),
        } | _table(
            ["time", "speed_kn", "direction_to_deg"],
            [
                [
                    p.time.isoformat(),
                    round(p.current_speed_kn, 2),
                    None
                    if p.current_direction_to_deg is None
                    else round(p.current_direction_to_deg),
                ]
                for p in currents
            ],
        )
    heights = [p for p in points if p.tide_height_m is not None]
    if heights:
        values = [p.tide_height_m for p in heights]
        if max(values) - min(values) >= TIDE_RANGE_RELEVANCE_THRESHOLD_M:
            source = next((p.current_source for p in heights if p.current_source), None)
            out["tide"] = {
                # Where an atlas withholds a dead current it still gives the
                # height; the "unknown" label is the current's, not the tide's.
                "source": None if source == UNKNOWN_CURRENT_SOURCE else source,
            } | _table(
                ["time", "height_m"],
                [[p.time.isoformat(), round(p.tide_height_m, 2)] for p in heights],
            )
    return out


# A tidal-stream answer holds one row per step. 400 covers four days at 15
# minutes or a week at 30, more than any question about a pass needs, and
# keeps the reply short enough for the model to read whole.
MAX_TIDAL_STEPS = 400


def _runs(times: list[datetime], values: list[float | None], keep: Any) -> list[dict[str, Any]]:
    """The stretches where ``keep(value)`` holds, each with its strongest value.

    A stretch of a single step is dropped: at the edge of the window it is the
    tail of a stream that turned before the window began, a window of no
    length that reads like a bug.
    """
    out: list[dict[str, Any]] = []
    start: datetime | None = None
    last = peak = None

    def close() -> None:
        if last != start:
            out.append(
                {"start": start.isoformat(), "end": last.isoformat(), "peak_kn": round(peak, 2)}
            )

    for t, v in zip(times, values, strict=True):
        if v is not None and keep(v):
            if start is None:
                start, peak = t, v
            elif abs(v) > abs(peak):
                peak = v
            last = t
        elif start is not None:
            close()
            start = None
    if start is not None:
        close()
    return out


def _turning_points(
    times: list[datetime], values: list[float | None], highest: bool
) -> list[tuple[datetime, float]]:
    """Local maxima (``highest``) or minima of a sampled series.

    As exact as the step: at 30 minutes, a high water or a slack lands within
    a quarter of an hour of the time given.
    """
    out: list[tuple[datetime, float]] = []
    for i in range(1, len(values) - 1):
        a, b, c = values[i - 1], values[i], values[i + 1]
        if a is None or b is None or c is None:
            continue
        if (highest and b > a and b >= c) or (not highest and b < a and b <= c):
            # Two wiggles of one turn of the tide (a rotary stream at the
            # Fromveur dips twice an hour apart): one event, the extreme one.
            if out and times[i] - out[-1][0] < timedelta(hours=2):
                if (b > out[-1][1]) if highest else (b < out[-1][1]):
                    out[-1] = (times[i], b)
                continue
            out.append((times[i], b))
    return out


def _bare_bundle(lat: float, lon: float, times: list[datetime]) -> ForecastBundle:
    """A sea series with every field empty, for the atlases to fill alone."""
    return ForecastBundle(
        lat=lat,
        lon=lon,
        start=times[0],
        end=times[-1],
        sea=SeaSeries(
            points=tuple(
                SeaPoint(
                    time=t,
                    wave_height_m=None,
                    wave_period_s=None,
                    wave_direction_deg=None,
                    wind_wave_height_m=None,
                    swell_wave_height_m=None,
                )
                for t in times
            )
        ),
    )


def _single_tide(
    adapter: MarineDataAdapter, route: list[Point], report: Any, tz: tzinfo | None
) -> tuple[dict[str, Any], TideEnds]:
    """The tide fields of one passage (single mode), and the curves they come from."""
    found = tide_ends(adapter, route, report.departure_time, report.arrival_time)
    fields = tide_fields(adapter, found, report.departure_time, report.arrival_time, tz)
    return fields, _known(found)


def _single_facts(
    adapter: MarineDataAdapter,
    route: list[Point],
    report: Any,
    score: Any,
    limits: TripLimits,
    dep: datetime,
) -> tuple[dict[str, Any], RouteFacts]:
    """The tide fields and the facts of one passage (single mode)."""
    tide, curves = _single_tide(adapter, route, report, dep.tzinfo)
    notices = [{"code": n.code, "message": n.message} for n in report.notices]
    notices += [{"code": w.code, "message": w.message} for w in score.warnings]
    facts = route_facts(
        [report],
        [{"level": score.level, "notices": notices} | tide],
        route,
        curves=curves,
        limits=limits,
        first_departure=dep,
    )
    return tide, facts


def _tide_turns(times: list[datetime], heights: list[float | None]) -> dict[str, Any]:
    """The high and low waters of a height series."""
    return {
        key: [
            {"time": t.isoformat(), "height_m": round(v, 2)}
            for t, v in _turning_points(times, heights, highest=highest)
        ]
        for key, highest in (("high_waters", True), ("low_waters", False))
    }


# How far around the point a stronger stream is looked for, and every how much.
_NEARBY_NM = 2.0
_NEARBY_STEP_NM = 0.5


def _stronger_nearby(
    adapter: CompositeMarineAdapter, lat: float, lon: float, start: datetime
) -> str | None:
    """A note when the stream runs much harder close to the point asked for.

    An assistant places a pass from memory, often a mile beside it: at
    Port-Navalo it read 1.2 kn and gave it for the entrance, where 5 run. The
    values served stay those of the point; this only says what they are not.
    Compared over one tidal day, whatever the window asked for: at slack
    water every point is weak.
    """
    day = [start + timedelta(hours=h) for h in range(25)]

    def peak(at_lat: float, at_lon: float) -> float:
        sea = adapter.apply_atlases(_bare_bundle(at_lat, at_lon, day), at_lat, at_lon).sea
        return max((p.current_speed_kn or 0.0 for p in sea.points), default=0.0)

    rings = int(_NEARBY_NM / _NEARBY_STEP_NM)
    # Closest first: of two places as strong, the nearest is named.
    around = sorted(
        (
            (north * _NEARBY_STEP_NM, east * _NEARBY_STEP_NM)
            for north in range(-rings, rings + 1)
            for east in range(-rings, rings + 1)
            if 0 < math.hypot(north, east) <= rings
        ),
        key=lambda place: math.hypot(*place),
    )
    here = peak(lat, lon)
    best, there = here, None
    for north, east in around:
        at_lat = lat + north / 60
        at_lon = lon + east / 60 / math.cos(math.radians(lat))
        found = peak(at_lat, at_lon)
        if found > best:
            best, there = found, (north, east, at_lat, at_lon)
    # Under a knot more, or half as much again, it is the same stream.
    if there is None or best < here + 1.0 or best < 1.5 * here:
        return None
    north, east, at_lat, at_lon = there
    way = _compass(math.degrees(math.atan2(east, north)))
    return (
        f"these values are those of this point only, {here:.1f} kn at most that day. "
        f"{math.hypot(north, east):.1f} nm to the {way}, at {at_lat:.4f}, {at_lon:.4f}, the "
        f"stream reaches {best:.1f} kn. The stream changes a lot over this distance: check on the "
        "chart which of the two is on the route"
    )


def _unknown_nearby(adapter: CompositeMarineAdapter, lat: float, lon: float) -> str | None:
    """A note when a pass close by has a stream we cannot give.

    Beside :func:`_stronger_nearby`, which compares served values and so stays
    silent there: a mile off the Étel bar the answer is a weak stream, and
    nothing would say that 6 kt may run on the bar.
    """
    for name, at_lat, at_lon in known_passes_near(lat, lon, _NEARBY_NM * 1.852):
        here = passes_at(at_lat, at_lon, answering_source(adapter, at_lat, at_lon)).unknown
        if here is None or here.zone != name:
            continue
        north = at_lat - lat
        east = (at_lon - lon) * math.cos(math.radians(lat))
        way = _compass(math.degrees(math.atan2(east, north)))
        return (
            f"{math.hypot(north, east) * 60:.1f} nm to the {way}, at {at_lat:.4f}, {at_lon:.4f}: "
            f"{_unknown_text(here)}"
        )
    return None


def _tidal_stream_view(
    adapter: MarineDataAdapter,
    lat: float,
    lon: float,
    times: list[datetime],
    heading_deg: float | None,
) -> dict[str, Any]:
    """The atlas prediction at a point, without a single weather request.

    Runs the cascade ``plan_passage`` applies leg by leg (unknown zones, SHOM
    up close, then the harmonic atlases, with the rest of the current added)
    on a bare series of times, so a pass reads here exactly as it does in a
    plan. Where neither an atlas nor the global model's parts answer it is
    "not covered": Open-Meteo's total costs a request, and
    ``get_marine_forecast`` already returns it where it matters.
    """
    link = build_explore_url(lat, lon)
    if not isinstance(adapter, CompositeMarineAdapter):
        return {
            "covered": False,
            "reason": "no tidal atlas is loaded on this server",
            "openwind_url": link,
        }
    points = adapter.apply_atlases(_bare_bundle(lat, lon, times), lat, lon).sea.points
    source = next((p.current_source for p in points if p.current_source), None)
    # What would have answered, the global model included: at Cordemais it holds a
    # fifth of the stream, at the Swellies nothing of it, and sending the caller to
    # it would be no better.
    verdict = passes_at(lat, lon, answering_source(adapter, lat, lon))
    if verdict.unknown is not None:
        heights = [p.tide_height_m for p in points]
        return {
            "covered": False,
            "reason": _unknown_text(verdict.unknown),
            **(_tide_turns(times, heights) if any(h is not None for h in heights) else {}),
            "openwind_url": link,
        }
    if source == UNKNOWN_CURRENT_SOURCE:
        return {
            "covered": False,
            "reason": _NO_SOURCE,
            "openwind_url": link,
        }
    heights = [p.tide_height_m for p in points]
    if source is None:
        # Set aside on purpose (a weak tide, or a box the global model reads
        # better): the current is real, and the tide often still an atlas's.
        has_height = any(h is not None for h in heights)
        set_aside = has_height or any(
            d.reason in ("weak_tide", "excluded") for d in adapter.marc.declined_at(lat, lon)
        )
        unknown_near = _unknown_nearby(adapter, lat, lon)
        return {
            "covered": False,
            **({"unknown_nearby": unknown_near} if unknown_near else {}),
            "reason": (
                "the global model reads the current better than the tidal atlases here: call "
                "get_marine_forecast for its strength and direction"
                if set_aside
                else "no tidal atlas covers this point (most of the Mediterranean, the open "
                "sea); get_marine_forecast reports the global model's current where it matters"
            ),
            **(_tide_turns(times, heights) if has_height else {}),
            "openwind_url": link,
        }
    speeds = [p.current_speed_kn for p in points]
    dirs = [p.current_direction_to_deg for p in points]
    if all(h is None for h in heights):
        # SHOM C2D primes on the current and carries no height; MARC still has
        # the height at that point, as the web's tide chart shows it.
        predicted = adapter.marc.predict_height_series(lat, lon, times)
        if predicted is not None:
            heights = [float(v) for v in predicted[0]]
    along = (
        [
            None if s is None or d is None else s * math.cos(math.radians(d - heading_deg))
            for s, d in zip(speeds, dirs, strict=True)
        ]
        if heading_deg is not None
        else None
    )
    columns = ["time", "speed_kn", "direction_to_deg"]
    columns += ["along_kn"] if along is not None else []
    columns += ["height_m"] if any(h is not None for h in heights) else []

    def r2(v: float | None) -> float | None:
        return None if v is None else round(v, 2)

    rows = []
    for i, t in enumerate(times):
        row: list[Any] = [
            t.isoformat(),
            r2(speeds[i]),
            None if speeds[i] is None or dirs[i] is None else round(dirs[i]),
        ]
        if along is not None:
            row.append(r2(along[i]))
        if "height_m" in columns:
            row.append(r2(heights[i]))
        rows.append(row)
    stronger = _stronger_nearby(adapter, lat, lon, times[0])
    unknown_near = _unknown_nearby(adapter, lat, lon)
    strongest = max((s for s in speeds if s is not None), default=0.0)
    out: dict[str, Any] = {
        "lat": lat,
        "lon": lon,
        "covered": True,
        "source": source,
        "confidence": confidence_for_point(lat, lon, source),
        "heading_deg": heading_deg,
        **({"stronger_nearby": stronger} if stronger else {}),
        **({"unknown_nearby": unknown_near} if unknown_near else {}),
        "periods": _stream_periods(times, speeds, dirs),
        **({"which_way": _WHICH_WAY} if heading_deg is None else {}),
        **({"note": TIDE_ONLY} if is_tide_only(adapter, lat, lon, times[0]) else {}),
        "points": _table(columns, rows),
        # Slack: the dips where the stream nearly stops. A pass with a
        # double-humped flood also dips to 2 kt mid-tide, which is no slack:
        # keep the dips under a quarter of the day's strongest stream, or
        # under half a knot where the stream is weak all day.
        "slack": [
            {"time": t.isoformat(), "speed_kn": round(v, 2)}
            for t, v in _turning_points(times, speeds, highest=False)
            if v <= max(0.5, 0.25 * strongest)
            # A current of the open sea never turns: its dips are no slack.
            and (source != GLOBAL_CURRENT_SOURCE or strongest > 1.0)
        ],
    }
    if any(h is not None for h in heights):
        out |= _tide_turns(times, heights)
    if along is not None:
        out["stream_with_you"] = _runs(times, along, lambda v: v >= CURRENT_RELEVANCE_THRESHOLD_KN)
        out["stream_against_you"] = _runs(
            times, along, lambda v: v <= -CURRENT_RELEVANCE_THRESHOLD_KN
        )
    if verdict.underestimated is not None:
        out["warning"] = _too_low_text(verdict.underestimated)
    if (
        source.startswith(("shom_c2d", "marc_"))
        and adapter.shom is not None
        and adapter.shom.ref_ports
    ):
        out["tide_coefficient"] = adapter.shom.tide_coefficient(times[0])
    out["openwind_url"] = link
    return out


def _tool_result(
    structured: dict[str, Any],
    meta: dict[str, Any] | None = None,
    *,
    tz: tzinfo | None = None,
) -> CallToolResult:
    """The result the SDK would build from ``structured``, compact, plus a ``_meta``.

    Every instant goes out in ``tz``, the offset the caller sent (see
    ``_in_zone``). The text block is the JSON without the SDK's two-space
    indent, a third of the characters the model reads; the ``_meta`` goes to
    the widget.
    """
    structured = _in_zone(structured, tz)
    meta = _in_zone(meta, tz) if meta else meta
    return CallToolResult(
        content=[TextContent(type="text", text=json.dumps(structured, ensure_ascii=False))],
        structured_content=structured,
        _meta=meta,
    )


def build_server(
    *,
    adapter: MarineDataAdapter | None = None,
    land_mask: LandMask | None = None,
    tool_timeout_s: float | None = None,
    repair_pool: RepairPool | None = None,
    compute: ComputeGate | None = None,
) -> MCPServer:
    """Build an MCP server with all OhMyWind tools registered.

    Args:
        adapter: optional `MarineDataAdapter` used by data-fetching tools.
            Defaults to a ``CompositeMarineAdapter`` that wraps a fresh
            ``OpenMeteoAdapter`` and stacks two coastal-detail sources on
            top: the SHOM Atlas C2D registry under ``SHOM_C2D_DIR`` (when
            built and shipped), and the MARC PREVIMER atlases under
            ``MARC_ATLAS_DIR``. Either or both can be absent; the cascade
            degrades gracefully (SHOM > MARC > SMOC). Override the whole
            adapter in tests.

            A deployment that also serves the REST API passes the adapter
            the API built, so the two shells share one HTTP connection pool,
            one 30 min forecast cache and one copy of the atlases. Left to
            itself this factory loads its own registries, which is right for
            the stdio runner (the only process where it is alone) and was
            5 MB and 51 ms of pure duplication in the Space (audit M5).
        land_mask: the coarse land mask ``plan_passage`` checks routes
            against. Defaults to ``land_mask.npz`` next to the atlases, under
            ``MARC_ATLAS_DIR`` or else ``SHOM_C2D_DIR``, with the water of
            the fine atlases cleared from it, as the REST API loads it;
            without the file the check finds nothing. A deployment
            that serves both shells passes the API's.
        tool_timeout_s: the deadline of every tool call, in seconds
            (``OPENWIND_MCP_TOOL_TIMEOUT_S``, default 90; 0 disables it). See
            ``guards.py``.
        repair_pool: the fine shoreline routes are checked against and the
            worker that finds a route at sea, unused with
            ``OPENWIND_LAND_CHECK=coarse`` and ``OPENWIND_ROUTE_REPAIR=off``
            together. Defaults to a pool of its
            own on ``OPENWIND_ROUTE_GRIDS_DIR``, else the grids bundled with
            ``openwind_data``. A deployment that serves both shells passes
            the API's, so the web app and the connector repair a route with
            one code path, one set of grids and one worker.
        compute: where the tools compute, off the event loop and a few at a
            time (``openwind_data.compute``). Its own by default; a deployment
            that serves both shells passes the API's, or they would compete
            for the processor without knowing of each other.
    """
    # The transport is chosen where the server is mounted, not here: over HTTP
    # it has to be stateless and answer in JSON (see hf-space/app.py).
    #
    # No subscriptions: the tools and resources are fixed for the life of the
    # process. Left on, the server invites every client of the 2026-07-28
    # protocol to hold a stream open for a change that never comes.
    server: MCPServer = MCPServer(
        SERVER_NAME,
        instructions=SERVER_INSTRUCTIONS,
        version=SERVER_VERSION,
        subscriptions=False,
        extensions=[Skills(SKILLS_DIR)],
    )
    marc_dir = os.environ.get("MARC_ATLAS_DIR")
    shom_dir = os.environ.get("SHOM_C2D_DIR")
    # Read only when something below is built from them: a deployment that
    # hands in both the adapter and the mask (the Space) loads nothing twice.
    needs_registries = adapter is None or land_mask is None
    marc = MarcAtlasRegistry.from_directory(marc_dir) if marc_dir and needs_registries else None
    shom = ShomC2dRegistry.from_directory(shom_dir) if shom_dir and needs_registries else None
    if adapter is not None:
        fetch_adapter: MarineDataAdapter = adapter
    else:
        # ``compose_marine_adapter`` owns the "which tiers can this deployment
        # actually feed" rule. It used to be written out here and nowhere on
        # the REST side, which is how the same waypoint got SHOM currents over
        # MCP and 8 km SMOC over REST (audit M2).
        fetch_adapter = compose_marine_adapter(OpenMeteoAdapter(), marc, shom)
    land: LandMask = (
        land_mask
        if land_mask is not None
        else load_land_mask(marc_dir or shom_dir, marc=marc, shom=shom)
    )
    guard = functools.partial(
        guarded,
        timeout_s=tool_timeout_s if tool_timeout_s is not None else tool_timeout_from_env(),
        gate=compute or ComputeGate(),
    )
    # Route repair: off by default; ``compute`` or ``suggest`` from
    # OPENWIND_ROUTE_REPAIR, on the shoreline grids bundled with
    # openwind_data unless OPENWIND_ROUTE_GRIDS_DIR names others. Off, the
    # same search only serves a refusal (see ``LAND_CHECK_ENV``). It is a
    # second of work: it runs in a worker process, never on the event loop
    # the other requests share.
    repair_mode = parse_repair_mode(os.environ.get("OPENWIND_ROUTE_REPAIR"))
    repairing = repair_mode != "off"
    land_check = _land_check_from_env()
    # The pool holds the fine shoreline (3 MB, read on the first route) as
    # well as the worker, which starts with the first route to retrace.
    if not repairing and land_check == "coarse":
        repair_pool = None
    elif repair_pool is None:
        repair_pool = RepairPool(os.environ.get("OPENWIND_ROUTE_GRIDS_DIR"))
    if repairing:
        methodology_land, plan_land = _METHODOLOGY_LAND_REPAIR, _PLAN_LAND_REPAIR
    elif land_check == "coarse":
        methodology_land, plan_land = _METHODOLOGY_LAND_COARSE, _PLAN_LAND_COARSE
    else:
        methodology_land = _METHODOLOGY_LAND_FINE
        plan_land = _PLAN_LAND_FINE.replace(
            "{detour}", _PLAN_LAND_DETOUR if land_check == "detour" else ""
        )
    methodology = _METHODOLOGY.replace("{land_rule}", methodology_land)

    def land_faults(points: list[Point]) -> LandFaults:
        if land_check != "coarse" and repair_pool is not None:
            faults = fine_land_faults(points, repair_pool.fine)
            if faults is not None:
                return faults
        return coarse_land_faults(points, land)

    @server.resource(
        PLAN_UI_RESOURCE_URI,
        name="OhMyWind plan widget",
        mime_type=PLAN_UI_MIME,
        meta={
            "ui": {
                "csp": {
                    # The SDK bundle and Leaflet from unpkg (same CDN as the
                    # official ext-apps examples), the map tiles from OSM. No
                    # `frameDomains` because the widget renders inline —
                    # Claude.ai 2026-05 doesn't honour `frameDomains` anyway,
                    # see comment on `PLAN_CARD_HTML`.
                    "resourceDomains": PLAN_UI_RESOURCE_DOMAINS,
                },
                # The view draws no frame of its own and leaves its page
                # transparent: the host frames it (Claude on a phone always
                # does, on the web only when asked). To confirm on device.
                "prefersBorder": True,
            }
        },
    )
    def plan_widget_resource() -> str:
        """MCP Apps UI resource — renders the plan inline (no nested iframe).

        Receives the tool's ``structuredContent`` over postMessage (per the
        MCP Apps spec — the host pushes results to the iframe via a
        JSON-RPC dialect on the postMessage channel) and renders the choice
        of route and departure, then the figures of the one chosen, its
        alerts and a map of the route from ``waypoints``; one route at one
        departure is a small card, without choices nor map. The map is
        optional: without Leaflet or tiles, the rest still renders.
        """
        # Substituted at serve time: the widget's fallback CTA has to name the
        # same environment the deep-links point at, or a plan rendered on dev
        # would hand the tester a link to production. The tile URL comes from
        # the constant the CSP is derived from, so the two cannot drift.
        return PLAN_CARD_HTML.replace("__WEB_BASE__", WEB_BASE).replace(
            "__TILE_URL__", OSM_TILE_URL
        )

    # Every tool below spells out all four hints, including the two the spec
    # calls meaningful only when ``readOnlyHint`` is false. Redundant here by
    # the letter of the spec, but directory validators check for four booleans
    # rather than re-deriving the defaults, and a tool that omits them reads as
    # unannotated to them. Eight lines is cheaper than a rejected listing.
    @server.tool(
        annotations=ToolAnnotations(
            title="Calculation method",
            readOnlyHint=True,
            destructiveHint=False,
            idempotentHint=True,
            openWorldHint=False,
        ),
    )
    def read_me() -> str:
        """Return OhMyWind's calculation methodology as Markdown.

        Call this when the user asks how passage timing, complexity, or
        boat speed are computed (e.g. "comment c'est calculé ?",
        "what assumptions does the model use?", "is tacking modelled?").

        The returned text covers: polar lookup, default efficiency 0.75,
        VMG / tacking correction, wave derate, single-pass timing,
        compare-windows mode semantics, regional defaults, wind against
        current, short-period chop, what is intentionally not modelled, and
        the data attributions.
        """
        return methodology

    @server.tool(
        annotations=ToolAnnotations(
            title="Boat archetypes",
            readOnlyHint=True,
            destructiveHint=False,
            idempotentHint=True,
            openWorldHint=False,
        ),
    )
    def list_boat_archetypes() -> list[dict[str, Any]]:
        """List the boat archetypes with descriptive metadata.

        The LLM (or user) maps a commercial model (e.g. "Sun Odyssey 32") to one
        of these archetypes from the metadata — there is no server-side mapping.
        ``voile_aviron_16ft`` is for open sail-and-oar dinghies only (no cabin,
        rowed as well as sailed); a small cabin cruiser maps to ``cruiser_20ft``.
        """
        return [_archetype_summary(p) for p in list_archetypes()]

    @server.tool(
        annotations=ToolAnnotations(
            title="Marine forecast",
            readOnlyHint=True,
            destructiveHint=False,
            idempotentHint=True,
            openWorldHint=True,
        ),
    )
    @guard
    async def get_marine_forecast(
        lat: float,
        lon: float,
        start: str,
        end: str,
        models: list[str] | None = None,
    ) -> Annotated[CallToolResult, dict[str, Any]]:
        """Wind, sea, and where it matters current and tide, at one point.

        For the questions about a place rather than a passage: how hard it
        blows at Groix this afternoon, when the thermal breeze fills in, when
        the mistral eases, whether the models agree, what the swell does at a
        harbour entrance tonight.

        Args:
            lat: latitude in degrees.
            lon: longitude in degrees.
            start: ISO-8601 datetime with the user's UTC offset (e.g.
                "2026-05-01T08:00:00+02:00"). Every time in the answer comes
                back in that offset.
            end: ISO-8601 datetime, timezone-aware, at most sixteen days
                from today: no forecast reaches further.
            models: optional list of model names. Leave it unset for the
                automatic choice: AROME (1.3 km) wherever it reaches the
                window, and the next model that reaches its end when the
                window runs past two days. Name several models (``["arome",
                "icon_eu", "ecmwf", "gfs"]``) only when the user asks whether
                the models agree: each one costs a request.

        Returns hourly ``wind`` per model (speed, direction it comes from,
        gusts, in knots), ``sea`` (wave height, period, direction), and, only
        where they are material, ``current`` (speed in knots, direction it
        flows to, from a tidal atlas where one covers the point; a
        ``warning`` when it is known to be too low there) and ``tide``
        (height around mean sea level: read the range and the times of high
        and low water from it, not a depth over chart datum). Each series is
        a table: ``columns`` names the fields once, each of ``rows`` is one
        hour. ``current_unknown`` instead of ``current`` beside a pass whose
        stream no source here gives: why, and the published figure. Tell the
        user, it is not slack water. Also ``openwind_url``, the OhMyWind map
        centred on the point.

        No widget comes with this tool. The values are a model forecast,
        not a measurement of what is blowing right now.

        Pass a point at sea. Open-Meteo Marine answers from the nearest sea
        cell: a few kilometres inland the ``sea`` values are the open coast's
        (Guipavas, inland of Brest, gets the waves of the rade), further
        inland they come back null, the ``sea`` array present and empty of
        information rather than absent. Wind is always the point's own.

        Note: the first request after inactivity may incur ~5s of cold-start.

        """
        validate_point(lat, lon)
        start_dt, end_dt = read_window(start, end)
        check_forecast_window(start_dt, end_dt, _now())
        resolved = [_resolve_model(m) for m in models or []]
        if not resolved or AUTO_MODEL in resolved:
            resolved = _auto_forecast_models(start_dt, end_dt)
        bundle = await fetch_adapter.fetch(
            lat, lon, start_dt, end_dt, models=list(dict.fromkeys(resolved))
        )

        def deg(v: float | None) -> int | None:
            return None if v is None else round(v)

        view = (
            {
                "lat": bundle.lat,
                "lon": bundle.lon,
                "start": bundle.start.isoformat(),
                "end": bundle.end.isoformat(),
                "requested_at": bundle.requested_at.isoformat(),
                **({"warning": OUTDATED_FORECAST} if bundle.outdated else {}),
                "wind": {
                    model: _table(
                        ["time", "speed_kn", "direction_deg", "gust_kn"],
                        [
                            [p.time.isoformat(), p.speed_kn, deg(p.direction_deg), p.gust_kn]
                            for p in series.points
                        ],
                    )
                    for model, series in bundle.wind_by_model.items()
                },
                "sea": _table(
                    ["time", "wave_height_m", "wave_period_s", "wave_direction_deg"],
                    [
                        [
                            p.time.isoformat(),
                            p.wave_height_m,
                            p.wave_period_s,
                            deg(p.wave_direction_deg),
                        ]
                        for p in bundle.sea.points
                    ],
                ),
            }
            | _material_current_and_tide(fetch_adapter, lat, lon, bundle.sea.points)
            | {
                "openwind_url": build_explore_url(lat, lon),
            }
        )
        return _tool_result(view, tz=start_dt.tzinfo)

    @server.tool(
        annotations=ToolAnnotations(
            title="Tidal stream at a point",
            readOnlyHint=True,
            destructiveHint=False,
            idempotentHint=True,
            openWorldHint=False,
        ),
    )
    @guard
    async def get_tidal_stream(
        lat: float,
        lon: float,
        start: str,
        end: str,
        heading_deg: float | None = None,
        step_minutes: int = 30,
    ) -> Annotated[CallToolResult, dict[str, Any]]:
        """The stream and the tide at one point, with no weather request.

        For the questions about a pass or a harbour entrance: when to be at
        the Raz de Sein to carry the stream, when the Fromveur turns, how
        hard it runs at Port-Navalo tomorrow, when high water is at Chausey.
        The stream is the tide of the best atlas at that place (SHOM, MARC and
        others), plus the share of the general current and of the wave drift
        forecast for that hour (European waters, nine days ahead; the tide
        alone beyond): the same values ``plan_passage`` applies leg by leg.

        Args:
            lat: latitude in degrees, at sea, in the pass itself.
            lon: longitude in degrees.
            start: ISO-8601 datetime with the user's UTC offset; every time
                in the answer comes back in that offset.
            end: ISO-8601 datetime, timezone-aware. At most 400 steps.
            heading_deg: optional course through the point (true degrees,
                the direction you head to). With it, each step gets
                ``along_kn`` (positive: the stream carries you, negative: it
                stems you) and the answer lists the ``stream_with_you`` and
                ``stream_against_you`` windows. Give it whenever you know
                which way the user goes.
            step_minutes: 5 to 180, default 30.

        Returns ``covered``, ``source``, ``confidence``, ``stronger_nearby``
        (only when the stream runs much harder within 2 nm: where, and how
        hard), ``unknown_nearby`` (only when a pass within 2 nm has a stream
        no source here gives: tell the user), ``periods`` (which way
        the stream flows, from when to when, the heading it carries and the
        heading it slows: take the direction from here, never work it out from
        a slack or from the degrees), ``which_way`` (what to ask when no
        heading was given), ``points`` (a table:
        ``columns`` time, ``speed_kn``, ``direction_to_deg`` it flows to,
        ``along_kn``, ``height_m`` around mean sea level; one row per step),
        ``slack`` (the moments the stream nearly
        stops), ``high_waters`` / ``low_waters``, ``stream_with_you`` /
        ``stream_against_you`` when a heading is given, ``tide_coefficient`` (French
        national coefficient, Brest, on French atlases), a ``warning`` when
        the source is known to read the pass too low, and ``openwind_url``.

        In the open sea and most of the Mediterranean the whole answer comes
        from the global model (``source: "openmeteo_smoc"``, 8 km). Where it
        does not reach, ``covered`` is false and ``get_marine_forecast`` may
        still give a current. ``covered`` is false too at a
        pass whose stream no source here sees, or hardly: ``reason`` gives the
        published figure, and the high and low waters still come.

        The heights are the astronomical tide: no surge. The windows
        are facts about the stream, not a recommendation: weigh them against
        the wind (``get_marine_forecast``) and the whole passage
        (``plan_passage``). No widget comes with this tool.
        """
        validate_point(lat, lon)
        start_dt, end_dt = read_window(start, end)
        if not 5 <= step_minutes <= 180:
            raise ValueError(f"step_minutes must be in [5, 180], got {step_minutes}")
        step = timedelta(minutes=step_minutes)
        n_steps = int((end_dt - start_dt) / step) + 1
        if n_steps > MAX_TIDAL_STEPS:
            raise ValueError(
                f"requested {n_steps} steps, at most {MAX_TIDAL_STEPS}: "
                "shorten the window or widen step_minutes"
            )
        times = [start_dt + step * i for i in range(n_steps)]
        heading = None if heading_deg is None else heading_deg % 360
        return _tool_result(
            _tidal_stream_view(fetch_adapter, lat, lon, times, heading), tz=start_dt.tzinfo
        )

    @server.tool(
        annotations=ToolAnnotations(
            title="Check a passage before planning it",
            readOnlyHint=True,
            destructiveHint=False,
            idempotentHint=True,
            openWorldHint=False,
        ),
    )
    @guard
    async def check_passage(
        waypoints: list[dict[str, float]],
        departure: str,
        latest_departure: str | None = None,
        archetype: str | None = None,
        draught_m: float | None = None,
        night_ok: bool | None = None,
    ) -> Annotated[CallToolResult, dict[str, Any]]:
        """What to look up and ask before planning a trip from A to B.

        Call it once per trip, before ``plan_passage``. It costs no weather
        request and shows no card: the tide at both ends from the tidal
        atlases, the daylight, and a rough duration at the boat's cruising
        speed. Not needed for the same trip at another hour.

        Args:
            waypoints: list of ``{"lat": ..., "lon": ...}``, the two harbours
                at least; the points of the route in between refine the
                duration.
            departure: ISO-8601 datetime with the user's UTC offset, the
                earliest departure considered.
            latest_departure: optional, the latest one, at most fourteen days
                after. Leave it out when the user named one precise hour.
            archetype: optional, as in ``plan_passage``.
            draught_m, night_ok: what the user already said, so it is not
                suggested again.

        Returns:

        - ``daylight``: sunrise and sunset at the departure.
        - ``estimate_h``: duration without wind forecast or current, to size
          the day and nothing else. Never an arrival time.
          ``estimate_notice``: the straight line crosses land, and what the
          duration is then worth, if there is one.
        - ``departure_end`` / ``arrival_end``: ``high_waters`` and
          ``low_waters`` (time, height in metres above ``datum``, ``"ZH"``
          being chart datum) and ``day_max_range_m``. Instead, ``tide``
          with ``status: unknown`` and its reason where no source answers:
          the height is not known, which never means that water is missing.
        - ``suggest``: ``look_up_access``, the harbours whose sill, gate or
          lock is worth a web search, and ``ask``, what only the user knows.
          Empty lists: compute at once.
        - ``tide_notice``: with every height, a warning intended for the user:
          computed heights can be wrong inside a harbour.
        - ``next_step``: the same as ``suggest``, as one instruction.
        """
        pts = parse_waypoints(waypoints)
        draught = parse_draught(draught_m)
        boat = None
        if archetype is not None:
            try:
                boat = get_polar(archetype)
            except KeyError as exc:
                raise ValueError(f"unknown archetype: {exc}") from exc
        dep, latest = read_departures(departure, latest_departure or None)
        faults = land_faults(pts)
        around = (
            await _detour(repair_pool, pts, faults)
            if faults.crossings and repair_pool and land_check == "detour"
            else None
        )
        distance = sum(haversine_distance(a, b) for a, b in itertools.pairwise(around or pts))
        estimate_h = distance / cruise_speed_kn(boat, DEFAULT_EFFICIENCY)
        lands = dep + timedelta(hours=estimate_h)
        ends = [
            End(None, tide.reason, little_tide=little_tide(p.lat, p.lon))
            if isinstance(tide, TideUnknown)
            else End(tide)
            for p, tide in zip(
                (pts[0], pts[-1]),
                tide_ends(fetch_adapter, pts, dep, (latest or dep) + timedelta(hours=estimate_h)),
                strict=True,
            )
        ]
        sun = sun_times(pts[0].lat, pts[0].lon, dep.date(), dep.tzinfo)
        return _tool_result(
            check_view(
                *ends,
                departure=dep,
                latest_departure=latest,
                estimate_h=estimate_h,
                sunrise=sun.sunrise if sun else None,
                sunset=sun.sunset if sun else None,
                asked_at_night=latest is None
                and (
                    night_departure(pts[0].lat, pts[0].lon, dep)
                    or night_arrival(pts[-1].lat, pts[-1].lon, lands)
                ),
                draught_m=draught,
                night_ok=night_ok,
                land=("round" if around else "unknown") if faults.crossings else None,
            ),
            tz=dep.tzinfo,
        )

    async def plan_passage(
        waypoints: list[dict[str, float]],
        departure: str,
        archetype: str | None = None,
        efficiency: float = DEFAULT_EFFICIENCY,
        segment_length_nm: float = 10.0,
        model: str = AUTO_MODEL,
        max_hs_m: float | None = None,
        latest_departure: str | None = None,
        sweep_interval_hours: int = 1,
        target_eta: str | None = None,
        motor_threshold_kn: float | None = None,
        motor_speed_kn: float | None = None,
        min_upwind_twa_deg: float | None = None,
        route_label: str | None = None,
        alternatives: list[dict[str, Any]] | None = None,
        inland_waterway: bool = False,
        polar: PolarGrid | None = None,
        draught_m: float | None = None,
        night_ok: bool | None = None,
        departure_access: HarbourAccess | None = None,
        arrival_access: HarbourAccess | None = None,
    ) -> Annotated[CallToolResult, dict[str, Any]]:
        """Plan an A→B passage. Compare departure windows by default; pin a
        single departure only when the user gives an explicit time.

        ## Tool routing: read this first

        For a trip not checked yet in the conversation, ``check_passage``
        comes first: it says which harbour rule to look up and what to ask.
        Then classify the user's question:

        1. **Pure weather lookup at a point** ("y aura-t-il du vent à Cassis
           samedi à 14h ?", "quelles vagues dimanche au cap Sicié ?"): call
           ``get_marine_forecast``. Do NOT call
           ``plan_passage``: there's no route to plan.

        2. **Trajet question with a flexible date** ("Marseille → Porquerolles
           ce week-end", "demain ou après-demain", "dans les prochains jours"):
           call ``plan_passage`` in **compare-windows mode**, passing
           ``latest_departure`` (e.g. the end of the day, or earliest+48h)
           and ``sweep_interval_hours``: 1 where the tide matters at either
           end, 3 elsewhere. The window and the step are yours: the card
           shows every departure they give, no more and no less, so the user sees several departure scenarios
           side-by-side.
           This is the **default** for trajet planning: same API cost as a
           single passage thanks to cache prewarm, much more value.

        3. **Trajet with a precise hour pinned by the user** ("je pars demain
           à 8h", "départ Saturday 9am"): call ``plan_passage`` in single
           mode (no ``latest_departure``). Used for the final "show me the
           detailed plan for THIS departure" view, often after step 2.

        4. **Two ways to go** ("nord ou sud du Fromveur pour Ouessant ?",
           "par l'intérieur ou l'extérieur des Glénan ?", "Ré ou Aix
           demain ?"): one ``plan_passage`` call, the first route in
           ``waypoints`` and the others in ``alternatives`` (two at most),
           each with a short ``label`` saying how it goes ("Par le nord du
           Fromveur"). Every route is computed for the same departures, so
           the widget compares them cell by cell. Do not make one call per
           route.

        5. **When to be at a pass** ("à quelle heure au Raz de Sein ?",
           "quand renverse le courant au Fromveur ?"): ``get_tidal_stream``
           at the pass, with the course you will steer, and ``plan_passage``
           comparing departures, both in the same turn; then pick the
           departure that brings you there in the favourable window.

        6. **Methodology question** ("comment c'est calculé ?",
           "quelle efficacité par défaut ?"): call ``read_me``.

        Rule of thumb: if the user does NOT give an exact hour, prefer
        compare-windows. The widget renders one of the windows by default
        and the chat lets the user pick another.

        ## Waypoints must stay in the water

        {land_rule} Between every consecutive pair of
        waypoints the straight line must stay at sea. Add intermediate
        waypoints to round anything the direct line would cut: headlands,
        peninsulas, islands, shoals.

        - Toulon to Saint-Tropez: the direct line crosses the Massif des
          Maures. Pass south of the presqu'île de Giens, then round cap Bénat
          and cap Camarat before turning north into the gulf.
        - Brest to Douarnenez: the direct line crosses the presqu'île de
          Crozon. Exit the goulet, round the cap de la Chèvre, then head east
          into the bay.

        Keep about 1 NM of clearance off headlands, more with onshore wind or
        swell, and do not shave the inside of islands. Extra waypoints are
        close to free: the cap is 50, and sampling cost follows
        ``segment_length_nm`` and total distance, not the waypoint count. When
        in doubt, add the waypoint.

        Drawing a coherent route is hard for a language model: a detour round
        the wrong side of an archipelago, a waypoint off a plateau of rocks
        the coarse check does not see. The route is a draft:
        ``route_notice`` is a warning intended for the user, to check it on
        the map, then have it redrawn or move the waypoints in the web app
        (``openwind_url`` opens the plan there, waypoints editable). A route
        the user questions is redrawn and planned again.

        End every answer that gives a plan with one sentence telling the
        user to study the route on the map before relying on the timings:
        it was drawn by an assistant and, when ``route_changes`` is present,
        adjusted by an automatic router, and both are weak at drawing a
        route. Say it even when the plan looks fine.

        A waypoint that lands ashore has a second effect. Open-Meteo returns
        no sea state over land, so those samples carry a null wave height and
        the complexity score silently falls back to wind only, dropping the
        axis that would have flagged a rough passage.

        ## Returned payload

        Every time comes back in the UTC offset of ``departure``: send the
        user's own (``+02:00`` for France in summer) and read the times as
        their clock.

        The facts come first, as sentences: water missing or a gate closed at
        the departure, a gate closed on arrival and the wait, little water
        under the keel, a stream faster than the boat (the route cannot be held
        while it lasts), difficulty 5 of 5, gusts of 34 kn or more, night (at
        the departure, on arrival, or a whole one at sea),
        strong wind, the strongest current met from 2 kn ("avec vous" carries
        the boat, "contre vous" slows her: repeat that side as it is) and the
        hours of the leg it is on, a pass where our sources read too weak a
        stream or none, the broken sea where the wind meets the current, a long
        route. They are measures:
        nothing is ranked, set aside or recommended, the choice is yours and
        the user's. In compare-windows mode:

        - ``facts_by_departure``: the facts of each departure;
          ``facts_all_departures``: what is true of every one, said once.
        - ``not_given``: what the user has not said and the facts depend on
          (``draught_m``, ``night_ok``). ``not_checked``: a rule given that
          could not be compared, with the reason. ``look_up_access``:
          harbours whose access rule was not given on a tidal coast.

        In single mode the same facts are one list, ``facts``.

        Single mode:

        - ``passage``: per-segment timing report (distance_nm, duration_h,
          model used, segments[] with TWS/TWA/boat_speed/Hs and the sea
          state decided per segment, ``sea_level`` and ``sea_flag``, the side
          of the current seen from the boat, ``current_side`` in the middle
          of the leg and ``current_max_side`` at its strongest, warnings).
        - ``complexity``: 1-5 difficulty score with wind/sea breakdown and a
          human-readable rationale.
        - ``openwind_url``: deep-link to ohmywind.fr/plan that renders the
          same passage in the standalone web app.
        - ``waypoints``: the route planned, which the widget draws on a map:
          the one you sent, or its repair (see "Waypoints must stay in the
          water"), where each waypoint the server added carries
          ``"by_server": true``.
        - ``route_changes``: only when the server repaired the route, what
          it changed, one sentence per change.
        - ``route_label`` and ``alternatives[]``, only when you passed
          alternatives: each alternative has its ``label``, ``waypoints``,
          ``passage``, ``complexity`` and ``openwind_url``.
        - ``departure_tide`` / ``arrival_tide``: the tide at the first
          waypoint at departure and at the last one at arrival (see "Tide
          at both ends" below), only where a tidal atlas covers that end.
        - ``route_notice``: warning about the drawn route, intended for the
          user (see "Waypoints must stay in the water").
        - ``tide_notice``: with every water height, intended for the user:
          a computed height can be wrong inside a harbour.
        - ``polar_notice``: only when you passed ``polar``, intended for the
          user.
        - ``disclaimer``: usage warning intended for the user
          (decision-support tool, not a navigation instrument).

        Compare-windows mode (``latest_departure`` set):

        - ``mode``: ``"multi_window"``.
        - ``sweep``: ``earliest`` / ``latest`` / ``interval_hours`` /
          ``window_count``, and a ``note`` when the server narrowed the step.
        - ``windows[]``: each entry has ``departure``, its ``weekday``,
          ``arrival``, ``duration_h``, ``distance_nm``, ``complexity`` (level
          + label + rationale), ``conditions_summary`` (tws_min/max,
          predominant sail angle, hs_min/max), ``warnings`` (the difficulty
          first), ``openwind_url``, and ``departure_tide`` /
          ``arrival_tide`` where an atlas covers that end.
        - ``meta_warnings``: notes about the whole sweep or the route ("3
          fenêtres ignorées …": departures the forecast does not reach, tell
          the user; a long route sampled more sparsely). An alternative
          carries its own when it has any.
        - ``waypoints``: the route planned, once for all windows (see single
          mode), and ``route_changes`` when the server repaired it.
        - ``compare_url``: the same departures, or the routes at one departure,
          side by side in the web app. Also in single mode with alternatives.
        - ``route_label`` and ``alternatives[]``, only when you passed
          alternatives: each alternative has its ``label``, ``waypoints``
          and its own ``windows[]``, same departures.
        - ``route_notice``, ``tide_notice`` and ``polar_notice``: same as in
          single mode.
        - ``disclaimer``: usage warning intended for the user
          (decision-support tool, not a navigation instrument).

        ## Tide at both ends

        On a tidal coast the water at departure and arrival can decide the
        plan as much as the wind: a drying harbour, a sill, a bar. Each tide
        reading gives ``height_m`` in ``datum`` (``"ZH"``, chart datum, the
        reference of chart soundings and drying heights; ``"MSL"`` around
        mean sea level where the atlas has no chart datum, not comparable
        with a sounding), ``trend`` (rising / falling), the ``previous`` and
        ``next`` high or low water, ``cycle_range_m`` (range of the tide
        running then), ``day_max_range_m`` (largest range of that day there:
        under about 0.5 m the tide hardly matters), ``coefficient`` on French
        coasts, and ``source``. They are facts, not a verdict: whether the
        boat gets in depends on the harbour and its draught: pass
        ``departure_access``, ``arrival_access`` and ``draught_m`` and the
        server compares them, hour by hour. The prediction is good to about
        30 cm in open water, and closer than that to the limit the fact
        carries no figure. Inside a harbour it can be wrong by more, and
        nothing in the answer shows it: ``tide_notice`` says so, a warning
        intended for the user. When the height decides the departure, check
        it against the port's published tide table. On a tidal coast, sweep from early morning so departures that
        arrive with water are compared.
        No key means no atlas at that end (most of the Mediterranean).

        ``openwind_url`` opens this plan in the web app, where the route,
        departure and boat can be edited and the plan shared. It points at
        the environment this server is configured for, so it is the one to
        use rather than a URL composed by hand.

        ## How it renders

        On hosts that support MCP Apps (Claude, Claude Desktop, ChatGPT, VS
        Code Copilot, Goose, Postman, MCPJam), the response is automatically
        accompanied by an interactive widget served via the
        ``ui://openwind/plan-passage`` resource declared on this tool's
        ``_meta``. When there are departures or routes to compare it lists
        them, every departure computed, with a landmark on the least difficult
        and on the shortest; the one the user
        selects drives its figures, its alerts and a map of the route you
        drew: the user sees your waypoints, one more reason to keep every leg
        at sea. One route at one departure shows its figures on a small card.
        The legs are not in the widget: ``openwind_url`` opens them.

        On hosts without MCP Apps support (Cursor, Le Chat, terminal), no
        widget renders; the payload and ``openwind_url`` carry the plan.

        ## Args

            waypoints: list of ``{"lat": ..., "lon": ...}`` dicts, 2 to 50.
                Used exactly as drawn. Read "Waypoints must stay in the
                water" above before building it.
            departure: ISO-8601 datetime, timezone-aware.
            archetype: the boat. Pick it yourself from what the user sails,
                among these (``list_boat_archetypes`` returns the same list).
                Required, except when you pass ``polar``:
                {archetypes}
            efficiency: multiplier on polar speed. ``0.85`` racing, ``0.75``
                cruising (default), ``0.65`` loaded family cruising, ``0.55``
                heavy seas / fouled hull.
            segment_length_nm: target sub-segment length. Default 10 nm
                balances precision vs Open-Meteo budget; drop to 5 for tight
                coastal work, raise to 20 for long offshore legs.
            model: wind model. Default ``"auto"`` tries AROME (≤48 h) →
                ICON-EU (≤5 d) → ECMWF IFS 0.25° (≤10 d) → GFS (≤16 d).
                Pass ``arome``, ``icon_eu``, ``ecmwf`` or ``gfs`` to bypass.
            max_hs_m: optional max significant wave height (meters) over the
                route: pass it if you have a sea-state estimate from
                ``get_marine_forecast`` and want it factored into the score.
                Defaults to wind-only scoring.
            motor_threshold_kn: optional sail-speed floor (knots) under which
                the simulator switches to engine power. Must be paired with
                ``motor_speed_kn`` (either alone is ignored). Typical value
                2 kn: sailors fire up the engine rather than crawl in light
                wind. Leave unset for 100% sail. Range (0, 30].
            motor_speed_kn: optional speed under engine (knots) applied to
                segments where the sail estimate falls under
                ``motor_threshold_kn``. Typical 5-6 kn for a cruising boat.
                Range [0.5, 30].
            min_upwind_twa_deg: optional minimum sailable TWA (degrees)
                overriding the archetype's own value (42-50 deg depending on
                the boat). Pass it when you know the boat points better or
                worse than the archetype suggests. Range [25, 70].
            route_label: optional short name for the main route, shown in
                the widget when you pass alternatives ("Par le nord").
            alternatives: optional other routes for the same trip, at most
                two: ``[{"label": "Par le sud", "waypoints": [...]}, ...]``.
                Same departures, same boat, same rules for the waypoints
                (stay at sea). Each route costs its own forecast requests:
                pass them only when the user weighs two ways to go.
            inland_waterway: true only when the user sails up a river or a
                canal the shoreline counts as land (the Seine to
                Rouen, the Loire to Nantes): it turns the land check off for
                this call. Never set it to get past a refusal at sea; redraw
                the route instead.
            polar: optional, only when the user gives their own boat's polar
                (a VPP or measured grid), never one you made up. Its three
                fields are described on the argument itself; at most
                {polar_max} entries. It replaces the archetype's grid for
                every route and window, so ``archetype`` becomes optional:
                pass it if the user named the boat, otherwise leave it out
                rather than asking. ``efficiency`` still multiplies the grid
                (1.0 if it is what the boat really makes). ``openwind_url``
                cannot carry a polar: ``polar_notice`` says so, tell the user.
            draught_m: optional draught in metres (the part of the boat below
                the water, keel included), as the user gave it. Never guess
                it from the boat's size: without it the facts give the water
                over the sill instead.
            night_ok: optional, false when the user avoids sailing at night,
                true when they accept it. Leave it out when they did not say.
            departure_access: optional access rule of the departure harbour,
                as published: a sill, a water height, hours around high water
                or opening hours, always with its ``source``. Copy it, compute
                nothing: the server knows the tide.
            arrival_access: the same for the arrival harbour.

        ## Compare-windows mode (latest_departure set)

        When ``latest_departure`` is provided, the tool switches into a
        window-comparison call: it walks departure times from ``departure``
        up to ``latest_departure`` every ``sweep_interval_hours`` (default
        1 h). Returns ``{"mode": "multi_window", "sweep": {...}, "windows":
        [...]}`` instead of the single-passage payload. Each window contains
        ``departure``, ``arrival``, ``duration_h``, ``distance_nm``,
        ``complexity``, ``conditions_summary``, ``warnings``, and its own
        ``openwind_url``.

        ``target_eta``: optional ISO-8601 datetime. When set, only windows that
        arrive within ±2 h of the target are returned. If none match, all
        windows are returned with a ``meta_warnings`` note.

        ## Failure modes

        Raises ``ForecastHorizonError`` if the chosen model's horizon doesn't
        cover the passage and ``model != "auto"``. The error message names the
        failing model and suggests longer-range alternatives.

        """
        # Same guards, same wording as the REST layer. ``guarded`` turns
        # any exception raised here into an isError result carrying str(exc),
        # so the LLM reads the identical message a browser client would get.
        pts = parse_waypoints(waypoints)

        # Resolved up front so an unknown archetype reads as
        # "unknown archetype: 'foo'" (REST's wording) rather than the bare
        # KeyError string "'foo'" that get_polar surfaces from deep inside
        # the engine.
        if archetype is not None:
            try:
                get_polar(archetype)
            except KeyError as exc:
                raise ValueError(f"unknown archetype: {exc}") from exc

        # The caller's own polar, read by the same domain reader as REST and
        # refused with REST's "invalid polar: ..." wording, before any fetch.
        try:
            custom_polar = parse_polar(polar, strict=True)
        except ValueError as exc:
            raise ValueError(f"invalid polar: {exc}") from exc

        # A polar stands for the boat on its own: asking for an archetype on
        # top of it made a small model stop and question the user who had
        # just pasted their grid (bench of 2026-11-20). Without either there
        # is no boat to time, and the refusal lists the slugs so the next
        # call can pick one.
        named_archetype = archetype
        if archetype is None:
            if custom_polar is None:
                raise ValueError(
                    "archetype is required unless you pass polar; available: "
                    f"{sorted(p.name for p in list_archetypes())}"
                )
            # No slug to carry: the report and the link name no boat, and the
            # web app opens the link with the one set there.
            archetype = ""

        if min_upwind_twa_deg is not None and not 25.0 <= min_upwind_twa_deg <= 70.0:
            raise ValueError(f"min_upwind_twa_deg must be in [25, 70], got {min_upwind_twa_deg}")
        # The domain's bounds, refused loudly where REST drops them quietly:
        # a web form typo is better ignored, a model's call is better
        # corrected. motor_speed_kn=0 used to raise "float division by zero",
        # -5 to return a negative duration, 1e-6 a passage of 31 million hours.
        validate_motor(motor_threshold_kn, motor_speed_kn)
        limits = TripLimits(
            draught_m=parse_draught(draught_m),
            night_ok=night_ok,
            departure_access=parse_access(departure_access, "departure_access"),
            arrival_access=parse_access(arrival_access, "arrival_access"),
        )

        dep, latest_dep = read_departures(departure, latest_departure)
        if target_eta is not None:
            check_target_eta(target_eta, dep)
        model = _resolve_model(model)
        alts = _parse_alternatives(alternatives)
        main_label = (route_label or "Variante A").strip()[:40]
        main_added: list[int] = []
        alts_added: list[list[int]] = [[] for _ in alts]
        route_changes: list[str] = []
        if not inland_waterway:
            routes: list[tuple[str | None, list[Point]]] = [(main_label if alts else None, pts)]
            routes += [(label, p) for label, p in alts]
            repairs = [
                await repair_pool.repair(p) if repair_pool and repairing else None
                for _, p in routes
            ]
            faults = [land_faults(p) for _, p in routes]
            detours = [
                await _detour(repair_pool, p, f)
                if f and rep is None and repair_pool and land_check == "detour"
                else None
                for (_, p), f, rep in zip(routes, faults, repairs, strict=True)
            ]
            fixed, added, route_changes = _land_gate(routes, faults, repairs, repair_mode, detours)
            pts, main_added, alts_added = fixed[0], added[0], added[1:]
            alts = [(label, p) for (label, _), p in zip(alts, fixed[1:], strict=True)]
        changed = {"route_changes": route_changes} if route_changes else {}

        # Polar override: clone the archetype polar (or the caller's own
        # polar) with the caller's knobs, which win over the polar's own.
        # Motor requires BOTH values (same rule as ``_apply_motor``) so a
        # half-filled call never silently changes the result.
        polar_changes: dict[str, float] = {}
        if motor_threshold_kn is not None and motor_speed_kn is not None:
            polar_changes["motor_threshold_kn"] = float(motor_threshold_kn)
            polar_changes["motor_speed_kn"] = float(motor_speed_kn)
        if min_upwind_twa_deg is not None:
            polar_changes["min_upwind_twa_deg"] = float(min_upwind_twa_deg)
        base_polar = custom_polar if custom_polar is not None else get_polar(archetype)
        polar_override: BoatPolar | None = (
            replace(base_polar, **polar_changes) if polar_changes else custom_polar
        )
        polar_notice = None
        if custom_polar is not None:
            polar_notice = (
                POLAR_NOTICE.format(archetype=named_archetype)
                if named_archetype is not None
                else POLAR_NOTICE_NO_ARCHETYPE
            )
        closing = changed | _closing(route_changes, polar_notice)

        # The settings this plan was computed with, carried by every link so
        # the site recomputes the same plan (issue #534).
        link_settings: dict[str, Any] = {
            "motor_threshold_kn": motor_threshold_kn,
            "motor_speed_kn": motor_speed_kn,
            "efficiency": efficiency,
            "draught_m": limits.draught_m,
            "night": limits.night_ok,
        }

        def compare_url(chosen: str, compare: Slots | Tracks) -> dict[str, str]:
            """The one address of the comparison, on the main route at ``chosen``.

            Once in the payload, not on each departure: repeated there with
            the line of every other route, it weighed up to half as much again.
            """
            url = build_ohmywind_url(
                _route_view(pts, main_added),
                datetime.fromisoformat(chosen).astimezone(dep.tzinfo).isoformat(),
                archetype,
                compare=compare,
                **link_settings,
            )
            return {"compare_url": url}

        tracks = Tracks(
            main_label,
            [
                (label, _route_view(p, added))
                for (label, p), added in zip(alts, alts_added, strict=True)
            ],
        )

        # --- SWEEP MODE ---
        if latest_dep is not None:
            route_notes: list[str] = []

            async def sweep_route(route_pts, route_raw):
                return await _sweep_one_route(
                    route_pts,
                    route_raw,
                    dep=dep,
                    latest_dep=latest_dep,
                    archetype=archetype,
                    sweep_interval_hours=sweep_interval_hours,
                    efficiency=efficiency,
                    segment_length_nm=segment_length_nm,
                    adapter=fetch_adapter,
                    model=model,
                    polar_override=polar_override,
                    max_hs_m=max_hs_m,
                    target_eta=target_eta,
                    link_settings=link_settings,
                )

            reports, windows, effective_interval, meta_notices, curves = await sweep_route(
                pts, _route_view(pts, main_added)
            )
            facts = _facts_of_sweep(reports, windows, pts, curves, limits, dep)
            cards = [facts.card]
            body = sweep_view(
                earliest=dep,
                latest=latest_dep,
                interval_hours=effective_interval,
                windows=windows,
                meta_notices=meta_notices,
            ) | {"waypoints": _route_view(pts, main_added)}
            # The facts ahead of the rows of figures they come from.
            body = {"mode": body.pop("mode"), "sweep": body.pop("sweep")} | facts.payload | body
            if effective_interval > 1 and tide_matters(curves):
                body["sweep"]["note"] = STEP_NOTE
            body["windows"] = _model_windows(body["windows"], route_notes, dep.tzinfo)
            if alts:
                alt_entries = []
                for (label, alt_pts), alt_added in zip(alts, alts_added, strict=True):
                    alt_reports, alt_windows, _, alt_notices, alt_curves = await sweep_route(
                        alt_pts, _route_view(alt_pts, alt_added)
                    )
                    alt_facts = _facts_of_sweep(
                        alt_reports,
                        alt_windows,
                        alt_pts,
                        alt_curves,
                        limits.for_route(alt_pts, pts),
                        dep,
                    )
                    cards.append(alt_facts.card)
                    alt_entry = {
                        "label": label,
                        "waypoints": _route_view(alt_pts, alt_added),
                        **alt_facts.payload,
                        "windows": _model_windows(alt_windows, route_notes, dep.tzinfo),
                    }
                    if alt_notices:
                        alt_entry["meta_warnings"] = [n.message for n in alt_notices]
                    alt_entries.append(alt_entry)
                body |= {"route_label": main_label, "alternatives": alt_entries}
            if windows and (alts or len(reports) > 1):
                # Every departure computed, more than the rows when a target
                # arrival narrowed them.
                first, last = (
                    r.departure_time.astimezone(dep.tzinfo).isoformat()
                    for r in (reports[0], reports[-1])
                )
                body |= compare_url(
                    windows[0]["departure"],
                    tracks if alts else Slots(first, last, effective_interval),
                )
            body["meta_warnings"] = route_notes + list(body.get("meta_warnings") or [])
            body["how_to_read"] = HOW_TO_READ
            return _tool_result(
                _drop_notices(body | _tide_notice(body) | closing),
                {PLAN_UI_FACTS_META_KEY: {"routes": cards}},
                tz=dep.tzinfo,
            )

        # --- SINGLE MODE ---
        report = await _estimate_passage(
            pts,
            dep,
            archetype,
            efficiency=efficiency,
            segment_length_nm=segment_length_nm,
            adapter=fetch_adapter,
            model=model,
            polar_override=polar_override,
        )
        score = _score_complexity(report, max_hs_m=max_hs_m)

        tide, facts = _single_facts(fetch_adapter, pts, report, score, limits, dep)
        cards = [facts.card]
        body = (
            single_payload(facts)
            | _model_passage(report, score)
            | tide
            | {
                "openwind_url": build_ohmywind_url(
                    _route_view(pts, main_added), departure, archetype, **link_settings
                ),
                "waypoints": _route_view(pts, main_added),
            }
        )
        if alts:
            alt_entries = []
            for (label, alt_pts), alt_added in zip(alts, alts_added, strict=True):
                alt_report = await _estimate_passage(
                    alt_pts,
                    dep,
                    archetype,
                    efficiency=efficiency,
                    segment_length_nm=segment_length_nm,
                    adapter=fetch_adapter,
                    model=model,
                    polar_override=polar_override,
                )
                alt_raw = _route_view(alt_pts, alt_added)
                alt_score = _score_complexity(alt_report, max_hs_m=max_hs_m)
                alt_tide, alt_facts = _single_facts(
                    fetch_adapter,
                    alt_pts,
                    alt_report,
                    alt_score,
                    limits.for_route(alt_pts, pts),
                    dep,
                )
                cards.append(alt_facts.card)
                alt_entries.append(
                    {"label": label, "waypoints": _route_view(alt_pts, alt_added)}
                    | single_payload(alt_facts)
                    | _model_passage(alt_report, alt_score)
                    | alt_tide
                    | {
                        "openwind_url": build_ohmywind_url(
                            alt_raw, departure, archetype, **link_settings
                        )
                    }
                )
            body |= {"route_label": main_label, "alternatives": alt_entries}
            body |= compare_url(departure, tracks)
        return _tool_result(
            _drop_notices(body | _tide_notice(body) | closing),
            {PLAN_UI_FACTS_META_KEY: {"routes": cards}},
            tz=dep.tzinfo,
        )

    # Registered by hand so the description can carry the archetypes: a model
    # that reads them here picks the boat without a list_boat_archetypes round
    # trip, and the list comes from the polars, never from a copy.
    doc = plan_passage.__doc__ or ""
    indent = next(
        (ln[: len(ln) - len(ln.lstrip())] for ln in doc.splitlines() if "{archetypes}" in ln), ""
    )
    land_indent = next(
        (ln[: len(ln) - len(ln.lstrip())] for ln in doc.splitlines() if "{land_rule}" in ln), ""
    )
    plan_passage.__doc__ = (
        doc.replace("{archetypes}", _archetype_lines(indent=indent).lstrip())
        .replace("{polar_max}", f"{POLAR_MAX_TWS_ENTRIES} TWS x {POLAR_MAX_TWA_ENTRIES} TWA")
        .replace(
            "{land_rule}",
            _land_rule(plan_land, land_indent),
        )
    )
    server.tool(
        annotations=ToolAnnotations(
            title="Plan a passage",
            readOnlyHint=True,
            destructiveHint=False,
            idempotentHint=True,
            openWorldHint=True,
        ),
        meta={"ui": {"resourceUri": PLAN_UI_RESOURCE_URI}},
    )(guard(plan_passage))
    _inline_schema_refs(server, "plan_passage")

    return server


def _inline_schema_refs(server: MCPServer, tool_name: str) -> None:
    """Replace each ``$ref`` of a tool's input schema by what it points at.

    A typed argument (``PolarGrid``) makes pydantic emit ``$defs`` and a
    ``$ref``. Every client is expected to resolve them, and the weakest ones
    are the reason the argument is typed in the first place: the published
    schema stays flat, as it was before, so no model has to follow a pointer
    to learn the three field names.
    """
    schema = server._tool_manager._tools[tool_name].parameters
    defs = schema.pop("$defs", {})

    def resolve(node: Any) -> Any:
        if isinstance(node, dict):
            ref = node.get("$ref")
            if isinstance(ref, str) and ref.startswith("#/$defs/"):
                return resolve(defs[ref.removeprefix("#/$defs/")])
            return {k: resolve(v) for k, v in node.items()}
        if isinstance(node, list):
            return [resolve(v) for v in node]
        return node

    resolved = resolve(schema)
    schema.clear()
    schema.update(resolved)
