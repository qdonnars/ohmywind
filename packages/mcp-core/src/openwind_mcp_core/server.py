# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""FastMCP server factory.

`build_server()` returns a `FastMCP` instance with all tools registered. It is
cloud-agnostic: no Gradio, no `huggingface_hub`. The HF Spaces wrapper, the
local stdio runner, and any future deployment all import this same factory.

Tools exposed (V1):

1. ``list_boat_archetypes`` — descriptive list for LLM mapping ("Sun Odyssey 32"
   → ``cruiser_30ft``). No server-side mapping table.
2. ``get_marine_forecast`` — wind+sea around a point/window for one or more models,
   with current and tide where they matter.
3. ``get_tidal_stream`` — tidal stream and tide at a point, from the tidal
   atlases alone: no weather request.
4. ``plan_passage`` — single-shot end-to-end: timing along the polyline,
   1-5 complexity score, rendered MCP App widget, and ohmywind.fr deep-link.

## Rich rendering (MCP Apps)

``plan_passage`` declares ``_meta.ui.resourceUri`` pointing at
``ui://openwind/plan-passage`` — a sandboxed HTML resource that renders the
plan inline: the figures, a map of the route the model drew, and the per-leg
table. Hosts that support the MCP Apps spec (Claude,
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
import json
import math
import os
import re
import textwrap
from collections.abc import Sequence
from dataclasses import replace
from datetime import UTC, datetime, timedelta, tzinfo
from importlib.metadata import version as distribution_version
from typing import Annotated, Any, TypedDict

from mcp.server.fastmcp import FastMCP
from mcp.types import CallToolResult, TextContent, ToolAnnotations
from openwind_data.adapters.base import (
    CURRENT_RELEVANCE_THRESHOLD_KN,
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
from openwind_data.currents.land_mask import LandMask, load_land_mask
from openwind_data.currents.marc_atlas import MarcAtlasRegistry
from openwind_data.currents.narrow_pass import confidence_for_point, source_confidence
from openwind_data.currents.router import CompositeMarineAdapter, compose_marine_adapter
from openwind_data.currents.shom_c2d_registry import ShomC2dRegistry
from openwind_data.currents.tidal_gaps import unknown_pass_along
from openwind_data.currents.tide_facts import TideCurve, curve_times, tide_reading
from openwind_data.currents.unknown_zones import UNKNOWN_CURRENT_SOURCE
from openwind_data.routing import (
    BoatPolar,
    get_polar,
    list_archetypes,
    parse_waypoints,
    resolve_sweep_interval,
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
from openwind_data.routing.geometry import Point
from openwind_data.routing.land_check import land_crossings, waypoints_ashore
from openwind_data.routing.notices import Notice
from openwind_data.views import (
    filter_windows_by_target_eta,
    passage_envelope,
    route_points_view,
    sweep_view,
    widened_interval_warning,
    window_view,
)
from pydantic import ConfigDict, Field

from .guards import guarded, tool_timeout_from_env
from .render import (
    DEFAULT_EFFICIENCY,
    WEB_BASE,
    WEB_HOST,
    build_explore_url,
    build_ohmywind_url,
)

# MCP Apps UI resource URI for plan_passage. The host fetches this resource
# and renders it in a sandboxed iframe (see ``_PLAN_WIDGET_HTML`` for why it
# renders the plan itself rather than iframing ohmywind.fr/plan).
#
# The URI keeps its pre-rebrand ``openwind`` segment on purpose: it is an
# identifier hosts resolve, not display copy, so it moves with the Space and
# module renames rather than with this cosmetic pass.
PLAN_UI_RESOURCE_URI = "ui://openwind/plan-passage"
PLAN_UI_MIME = "text/html;profile=mcp-app"

# The name clients display for this server. Named rather than inlined into the
# FastMCP() call so a test can assert it: the cosmetic rebrand shipped with this
# value still on the old brand, because the sweep that renamed everything else
# matched "OpenWind" and "openwind.fr" and this one is lowercase and bare.
SERVER_NAME = "ohmywind"

# The version clients and directories display. Left unset, the SDK reports
# its own (``mcp`` 1.27.2 is what the directories showed). OhMyWind has one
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
- A trip from A to B (does it go, how long, which departure): plan_passage, \
comparing departures unless the user pins a time. A day out and back is two \
trips: plan the return as well.
- Two ways to go (north or south of an island, two destinations): one \
plan_passage call with alternatives.
- A cruise of several days (a week out of Biograd, a loop of the islands) is \
not one passage: read the days ahead at the cruising area with one \
get_marine_forecast call, and plan only the next leg.
- How OhMyWind computes: read_me.
Don't call OhMyWind's tools for questions that are not about weather, sea \
or tide (gear, \
regulations, marinas, formalities), nor for typical seasonal weather beyond \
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
same place and dates, and for a quick question compare departures every \
three to six hours, not every hour.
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

# Where the widget finds the legs of each sweep window: in the tool result's
# ``_meta``, which MCP Apps hands to the widget and keeps out of the model's
# context. A sweep row is compact on purpose (see ``window_view``): the legs of
# every window would put up to 336 times the segment count in front of the
# model, for a table only the widget draws.
PLAN_UI_LEGS_META_KEY = "ohmywind.fr/legs"
# The same, one entry per alternative route, in the order of ``alternatives``.
PLAN_UI_ALT_LEGS_META_KEY = "ohmywind.fr/alternatives_legs"

# Routes compared in one plan_passage call besides the main one. Two is the
# question sailors ask ("north or south of the Fromveur", "Ré or Aix"); each
# route costs its own requests, so the cap also bounds the call.
MAX_ALTERNATIVES = 2
_LEG_FIELDS = (
    "end_time",
    "tws_kn",
    "twa_deg",
    "hs_m",
    "boat_speed_kn",
    "current_kn",
    "current_to_deg",
)

# Body of the MCP Apps UI resource. Uses the official @modelcontextprotocol/
# ext-apps SDK from unpkg for the handshake (same pattern as qr-server /
# say-server / threejs-server reference examples in the ext-apps repo).
#
# Why we render the content INLINE rather than via a nested iframe to
# ohmywind.fr/plan: Claude.ai (as of 2026-05) does not honour the
# ``frameDomains`` CSP field — the inner iframe is blocked even when our
# resource declares ``_meta.ui.csp.frameDomains: ["https://ohmywind.fr"]``.
# Inspect with the network tab: ``mcp_apps?resource-src=https://unpkg.com``
# shows our ``resourceDomains`` got mapped to ``resource-src``, but no
# corresponding ``frame-src`` is added → the ohmywind.fr load gets a CSP
# refusal. Until that's fixed in the host, render the data directly. The
# CTA still links to ohmywind.fr (target="_blank") for the full app.
_PLAN_WIDGET_HTML = """<!doctype html>
<html lang="fr">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <meta name="color-scheme" content="light dark">
  <title>OhMyWind</title>
  <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"
    integrity="sha256-p4NxAoJBhIIN+hmNHrzRCf9tD/miZyoHS5obTRR9BMY=" crossorigin="">
  <style>
    /* Two layers of tokens. --ow-* are OhMyWind's own values, copied from
       packages/web/src/design/tokens.css (the view stands alone, nothing is
       imported). --c-* are what the rules use: the host's standard MCP Apps
       variable when it sends one, OhMyWind's value otherwise, so the view
       looks like its host in Claude and still reads in a host that sends
       nothing. Data colours (CX_COLORS, alerts) are fixed on purpose. */
    :root{
      --ow-bg:#ffffff;--ow-fg:#0d1117;--ow-fg2:#6b7280;--ow-line:rgba(13,17,23,.13);
      --ow-accent:#0f766e;--ow-on-accent:#ffffff;--ow-soft:rgba(15,118,110,.08);
      --ow-neutral:rgba(13,17,23,.05);--ow-skel:rgba(13,17,23,.07);
      --ow-warn-fg:#8a5200;--ow-warn-bg:rgba(251,191,36,.14);
      --ow-red-fg:#9b1c0c;--ow-red-bg:rgba(232,65,24,.10);
      --ow-sea:#dfe8ea;--ow-casing:#ffffff;--ow-ink:#4b5563;
      --ow-tiles:grayscale(.72) contrast(.94) brightness(1.03);
    }
    @media (prefers-color-scheme:dark){
      :root:not([data-theme="light"]){
        --ow-bg:#0d1117;--ow-fg:#e8eaf0;--ow-fg2:#8b95a8;--ow-line:rgba(232,234,240,.14);
        --ow-accent:#2dd4bf;--ow-on-accent:#062925;--ow-soft:rgba(45,212,191,.10);
        --ow-neutral:rgba(232,234,240,.06);--ow-skel:rgba(232,234,240,.08);
        --ow-warn-fg:#F2C94C;--ow-warn-bg:rgba(242,201,76,.10);
        --ow-red-fg:#FFA397;--ow-red-bg:rgba(232,65,24,.14);
        --ow-sea:#17212a;--ow-casing:#0d1117;--ow-ink:#b9bfcc;
        --ow-tiles:invert(1) hue-rotate(180deg) grayscale(.55) brightness(.82) contrast(.88);
      }
    }
    :root[data-theme="dark"]{
      --ow-bg:#0d1117;--ow-fg:#e8eaf0;--ow-fg2:#8b95a8;--ow-line:rgba(232,234,240,.14);
      --ow-accent:#2dd4bf;--ow-on-accent:#062925;--ow-soft:rgba(45,212,191,.10);
      --ow-neutral:rgba(232,234,240,.06);--ow-skel:rgba(232,234,240,.08);
      --ow-warn-fg:#F2C94C;--ow-warn-bg:rgba(242,201,76,.10);
      --ow-red-fg:#FFA397;--ow-red-bg:rgba(232,65,24,.14);
      --ow-sea:#17212a;--ow-casing:#0d1117;--ow-ink:#b9bfcc;
      --ow-tiles:invert(1) hue-rotate(180deg) grayscale(.55) brightness(.82) contrast(.88);
    }
    :root{
      --c-bg:var(--color-background-primary,var(--ow-bg));
      --c-fg:var(--color-text-primary,var(--ow-fg));
      --c-fg2:var(--color-text-secondary,var(--ow-fg2));
      --c-line:var(--color-border-primary,var(--ow-line));
      --c-font:var(--font-sans,-apple-system,BlinkMacSystemFont,"Segoe UI",system-ui,sans-serif);
      --c-radius:var(--border-radius-md,10px);
      --c-accent:var(--ow-accent);--c-on-accent:var(--ow-on-accent);
      --barmax:74px;--strip:132px;
    }
    [hidden]{display:none !important}
    *{box-sizing:border-box}
    /* iOS enlarges the text it judges too small, paragraphs but not the
       rest: the view sets its own sizes. */
    html{-webkit-text-size-adjust:100%;text-size-adjust:100%}
    /* ext-apps 0.4.0 measures the page at width:fit-content before telling
       the host its height: an ellipsised label then widens the page to its
       full text, and the height sent is the one of that wider, shorter
       page. Capped at the frame's width, the measure is the real one. */
    html{max-width:100vw}
    /* Inline, nothing scrolls vertically inside the view: a document taller
       than its frame would keep the finger that should scroll the chat. */
    html,body{margin:0;background:transparent;color:var(--c-fg);overflow:hidden;
      font:14px/1.4 var(--c-font);font-variant-numeric:tabular-nums}
    body{padding:16px}
    button{font:inherit;color:inherit;cursor:pointer;-webkit-tap-highlight-color:transparent}
    :focus-visible{outline:2px solid var(--c-accent);outline-offset:2px}
    h2{margin:0;font-size:16px;font-weight:600;letter-spacing:-.01em}
    svg{flex:none}

    .card{display:flex;flex-direction:column;gap:12px}
    .colL,.colR{display:flex;flex-direction:column;gap:12px;min-width:0}
    .colR .alertbox{order:-1}
    .head{display:flex;align-items:baseline;justify-content:space-between;gap:8px}
    .aside{font-size:13px;color:var(--c-fg2);white-space:nowrap}
    .metaw{display:flex;gap:6px;align-items:flex-start;margin-top:-4px;font-size:12.5px;
      line-height:1.35;color:var(--c-fg2)}
    .metaw svg{margin-top:1px}
    .legend{display:flex;justify-content:space-between;gap:8px;font-size:12px;color:var(--c-fg2)}
    .legend span:first-child{white-space:nowrap}
    .legend span:last-child{text-align:right}
    .segs + .legend{margin-top:12px}

    /* Departures strip: one column per departure, the whole column is the
       target. Beyond nine, fixed 36 px columns that scroll sideways. */
    .strip{display:flex;align-items:stretch;height:var(--strip);margin-top:10px;overflow-x:auto;
      overflow-y:hidden;scrollbar-width:none;overscroll-behavior-x:contain}
    .strip.scroll{-webkit-mask-image:linear-gradient(to right,#000 calc(100% - 28px),transparent);
      mask-image:linear-gradient(to right,#000 calc(100% - 28px),transparent)}
    .strip.scroll.at-end{-webkit-mask-image:none;mask-image:none}
    .strip::-webkit-scrollbar{display:none}
    .col{flex:1 0 36px;min-width:0;display:flex;flex-direction:column;align-items:center;gap:5px;
      padding:0 0 6px;border:0;border-radius:8px;background:transparent}
    .col[aria-checked="true"]{background:var(--ow-soft)}
    .col .day{align-self:flex-start;flex:none;height:14px;padding-left:3px;font-size:10.5px;
      color:var(--c-fg2);white-space:nowrap;overflow:visible}
    .col .zone{flex:1 1 0;position:relative;width:100%}
    .col .bar{position:absolute;left:50%;bottom:0;margin-left:-10px;width:20px;border-radius:5px;
      height:calc(14px + var(--barmax) * var(--r));display:flex;align-items:flex-end;justify-content:center;
      padding-bottom:2px;color:#10261a;font-size:11px;font-weight:700}
    .col[aria-checked="true"] .bar{box-shadow:0 0 0 2px var(--c-bg),0 0 0 4px var(--c-accent)}
    .col .tick{position:absolute;left:50%;margin-left:-15px;width:30px;height:4px;border-radius:2px;
      bottom:calc(12px + var(--barmax) * var(--r));box-shadow:0 0 0 1.5px var(--c-bg)}
    .col .t{flex:none;font-size:11px;font-weight:500;color:var(--c-fg2)}
    .col[aria-checked="true"] .t{font-weight:700;color:var(--c-fg)}
    .shortbars{--barmax:42px;--strip:100px}

    /* Routes: rows (one departure) or segments (with a strip below). */
    .routes{display:flex;flex-direction:column;gap:8px}
    .segs{display:flex;gap:8px}
    .rrow,.seg{display:flex;align-items:center;gap:8px;text-align:left;border-radius:10px;
      border:1.5px solid var(--c-line);background:transparent;padding:6px 10px;min-width:0}
    .rrow{min-height:52px}
    .seg{flex:1 1 0;min-height:48px}
    .segs.three{gap:6px}
    .segs.three .seg{padding:6px;gap:6px}
    .rrow[aria-checked="true"],.seg[aria-checked="true"]{border-color:var(--c-accent);background:var(--ow-soft)}
    .chip{flex:none;width:22px;height:22px;border-radius:11px;border:1.5px solid var(--c-fg2);
      display:flex;align-items:center;justify-content:center;font-size:12px;font-weight:700}
    [aria-checked="true"] > .chip{background:var(--c-accent);border-color:var(--c-accent);color:var(--c-on-accent)}
    .rtxt{flex:1;min-width:0}
    .rtxt b,.rtxt small{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
    .rtxt b{font-size:13.5px;font-weight:600}
    .rtxt small{font-size:12px;color:var(--c-fg2)}
    .lvl{flex:none;width:22px;height:22px;border-radius:11px;display:inline-flex;align-items:center;
      justify-content:center;color:#10261a;font-size:12px;font-weight:700}
    .lvl.sm{width:18px;height:18px;font-size:11px}

    /* Summary of the chosen departure. */
    .sum{padding-top:12px;border-top:1px solid var(--c-line)}
    .card.kind-A .sum{padding-top:0;border-top:0}
    .sumhead{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:6px 8px}
    .sumhead .what{min-width:0;font-size:15px;font-weight:600;white-space:nowrap;overflow:hidden;
      text-overflow:ellipsis}
    .badge{flex:none;display:inline-flex;align-items:center;gap:6px;height:26px;padding:0 10px;
      border-radius:13px;border:1px solid;font-size:12.5px;font-weight:600;white-space:nowrap}
    .badge i{width:8px;height:8px;border-radius:4px}
    .vals{display:grid;grid-template-columns:.8fr 1.1fr 1fr 1.15fr;gap:8px;margin-top:10px}
    .vals div{min-width:0}
    .vals .l{font-size:11px;letter-spacing:.4px;text-transform:uppercase;color:var(--c-fg2)}
    .vals .v{margin-top:2px;font-size:16px;font-weight:600;white-space:nowrap}
    .vals .u{font-size:11px;font-weight:400;color:var(--c-fg2)}
    .cmp{display:flex;align-items:center;gap:6px;margin-top:10px;font-size:13px;color:var(--c-fg2)}
    .cmp + .cmp{margin-top:4px}
    .cmp .who{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
    .cmp .when{flex:none;white-space:nowrap}

    /* One alert zone; the others fold behind "+N". */
    .alert{width:100%;display:flex;gap:8px;align-items:flex-start;min-height:44px;padding:10px;border:0;
      border-radius:10px;background:var(--ow-warn-bg);color:var(--ow-warn-fg);font-size:13px;
      line-height:1.35;text-align:left}
    .alert.red{background:var(--ow-red-bg);color:var(--ow-red-fg)}
    .alert.none{background:var(--ow-neutral);color:var(--c-fg2);padding:12px 10px}
    .alert svg{margin-top:1px}
    .alert .txt{flex:1;min-width:0}
    .alert .txt span{display:block}
    .alert .txt span + span{padding-top:8px}
    .alert .more{flex:none;display:inline-flex;align-items:center;gap:4px;padding:0 7px;border-radius:9px;
      border:1px solid currentColor;font-size:12px;font-weight:700;line-height:18px;opacity:.85}
    .alert[aria-expanded="true"] .more svg{transform:rotate(180deg)}

    /* Mini-map: inert, the whole of it one target. */
    .minimap{position:relative;display:block;width:100%;border-radius:10px;overflow:hidden}
    div.minimap[role="button"]{cursor:pointer}
    .map{height:104px;background:var(--ow-sea);pointer-events:none}
    .card.kind-A .map{height:150px}
    .card.kind-D .map{height:92px}
    .expand{position:absolute;right:6px;top:6px;z-index:500;width:26px;height:26px;border-radius:8px;
      background:var(--c-bg);border:1px solid var(--c-line);display:flex;align-items:center;justify-content:center}
    .remind{display:flex;gap:6px;align-items:flex-start;margin:6px 0 0;font-size:12px;line-height:1.35;
      color:var(--ow-warn-fg)}
    .remind svg{margin-top:1px}
    .alerts-open .mapslot,.nomap .mapslot{display:none}
    .alerts-open .remind,.nomap .remind{margin-top:0}
    .mapcol{display:flex;flex-direction:column}

    .actions{display:flex;gap:8px}
    .btn{flex:1 1 0;min-width:0;height:44px;display:flex;align-items:center;justify-content:center;gap:7px;
      border-radius:10px;font-size:14px;font-weight:600;white-space:nowrap;border:1px solid var(--c-line);
      background:transparent;color:var(--c-fg)}
    .btn.primary{border-color:var(--c-accent);background:var(--c-accent);color:var(--c-on-accent)}
    /* Under 380 px two labelled buttons do not fit at equal widths: each takes
       the width of its label and the text shrinks a notch. */
    @media (max-width:379px){
      .actions{gap:6px}
      .actions .btn{flex:1 1 auto;font-size:13px;gap:5px;padding:0 6px}
    }
    .empty{font-size:13px;color:var(--c-fg2);margin:0}

    /* Waiting, failure. */
    .wait{display:flex;flex-direction:column;gap:12px;min-height:var(--reserve,560px)}
    .wait p,.failed p{margin:0;font-size:13px;color:var(--c-fg2)}
    .sk{border-radius:10px;background:var(--ow-skel)}
    .failed{display:flex;flex-direction:column;gap:8px}
    .failed .errmsg{font-size:12px;display:-webkit-box;-webkit-box-orient:vertical;
      -webkit-line-clamp:2;overflow:hidden}
    .failed .btn{flex:none;margin-top:6px}

    /* Leaflet, muted so the coloured legs read first; dark tiles are the
       light OSM ones inverted, another provider would be another origin. */
    .map.leaflet-container{background:var(--ow-sea);font:inherit}
    .map .leaflet-tile-pane{filter:var(--ow-tiles)}
    /* Leaflet blends tiles with plus-lighter against seams; inside the
       filtered pane that draws light hairlines at fractional zooms. */
    .map img.leaflet-tile{mix-blend-mode:normal}
    .map .leaflet-control-attribution{background:color-mix(in srgb,var(--c-bg) 75%,transparent);
      color:var(--c-fg2);font-size:9px;line-height:1.3;padding:0 4px}
    .map .leaflet-control-attribution a{color:inherit}
    .map .ow-icon{background:none;border:0}
    .mchip{display:flex;align-items:center;justify-content:center;width:18px;height:18px;border-radius:9px;
      font-size:11px;font-weight:700;border:1px solid var(--c-line);background:var(--c-bg);color:var(--c-fg)}
    .mchip.on{background:var(--c-accent);color:var(--c-on-accent);border-color:var(--c-accent)}
    .map .leaflet-tooltip.ow-tip{background:var(--c-bg);color:var(--c-fg);border:1px solid var(--c-line);
      box-shadow:0 1px 3px rgba(0,0,0,.18);font-weight:600;font-size:11px;padding:1px 6px;border-radius:6px}
    .map .leaflet-tooltip.ow-tip::before{display:none}

    /* From 600 px (Claude on a computer): two columns, the map on the right. */
    @media (min-width:600px){
      .card{display:grid;grid-template-columns:minmax(0,1fr) 300px;column-gap:24px;row-gap:16px}
      .colL{grid-column:1}
      .colR{grid-column:2}
      .colR .alertbox{order:2}
      .map,.card.kind-A .map,.card.kind-D .map{height:196px}
      .alerts-open:not(.nomap) .mapslot{display:block}
      .alerts-open:not(.nomap) .remind{margin-top:6px}
      .actions{grid-column:1 / span 2;justify-content:flex-end}
      .actions .btn{flex:0 0 204px}
    }
    /* Fullscreen (a side panel on a computer): the map fixed on top and
       live, the detail scrolling under it, the way to the app at the
       bottom. The panel is the only thing that scrolls. */
    html.full,html.full body{height:100%}
    html.full body{padding:0;background:var(--c-bg)}
    .fs{display:flex;flex-direction:column;height:100vh;
      padding:var(--sa-t,0px) var(--sa-r,0px) 0 var(--sa-l,0px)}
    .fs.kind-A .sum{padding-top:0;border-top:0}
    .fsmap{flex:none;position:relative;height:min(40vh,280px)}
    .fsmap .map{height:100%;pointer-events:auto}
    .legback{position:absolute;left:8px;bottom:8px;z-index:800;height:44px;padding:0 14px;border-radius:22px;
      border:1px solid var(--c-line);background:var(--c-bg);font-size:13px;font-weight:600;white-space:nowrap}
    .fspanel{flex:1 1 0;min-height:0;overflow-y:auto;overscroll-behavior:contain;padding:14px 16px 20px;
      border-top:1px solid var(--c-line);display:flex;flex-direction:column;gap:12px}
    .fsbar{flex:none;padding:10px 16px calc(10px + var(--sa-b,0px));border-top:1px solid var(--c-line)}
    .fsbar .btn{width:100%;height:48px;border-radius:12px;font-size:15px}
    .sec{margin:8px 0 -4px;font-size:13px;font-weight:600;letter-spacing:.3px;color:var(--c-fg2)}
    .sail{margin:8px 0 0;font-size:13px;color:var(--c-fg2)}
    .alerts{padding:2px 10px;border-radius:10px;background:var(--ow-warn-bg);color:var(--ow-warn-fg);
      font-size:13.5px;line-height:1.4}
    .alerts.red{background:var(--ow-red-bg);color:var(--ow-red-fg)}
    .alerts div{display:flex;gap:8px;padding:8px 0}
    .alerts svg,.notice svg{margin-top:1px}
    .notice{display:flex;gap:8px;padding:10px;border-radius:10px;font-size:13.5px;line-height:1.4;
      border:1px solid color-mix(in srgb,var(--ow-warn-fg) 40%,transparent)}
    .notice > svg{color:var(--ow-warn-fg)}
    .legs{--cols:24px 46px minmax(0,1fr) 44px 44px 48px}
    .legs.cur{--cols:24px 46px minmax(0,1fr) 40px 40px 44px 56px}
    .lhead,.lrow{display:grid;grid-template-columns:var(--cols);gap:0 6px;align-items:center;padding:0 2px}
    .lhead span{white-space:nowrap}
    .lhead{padding-bottom:6px;font-size:11px;letter-spacing:.4px;text-transform:uppercase;color:var(--c-fg2)}
    .lrow{width:100%;min-height:44px;border:0;border-top:1px solid var(--c-line);background:transparent;
      text-align:left;font-size:14px}
    .lrow[aria-pressed="true"]{background:var(--ow-soft);box-shadow:inset 3px 0 0 var(--c-accent)}
    .lrow span{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
    .num{width:20px;height:20px;border-radius:10px;color:#10261a;font-size:11px;font-weight:700;
      display:flex;align-items:center;justify-content:center}
    .ra{text-align:right}
    .curarr{display:inline-block;margin-left:2px}
    .dayh{padding:12px 2px 6px;font-size:12px;font-weight:600;color:var(--c-fg2)}
    .drow{width:100%;min-height:56px;display:flex;align-items:center;gap:10px;padding:6px 10px;border:0;
      border-top:1px solid var(--c-line);background:transparent;text-align:left}
    .drow[aria-checked="true"]{background:var(--ow-soft);box-shadow:inset 3px 0 0 var(--c-accent)}
    .radio{flex:none;width:16px;height:16px;border-radius:8px;border:2px solid var(--c-fg2);
      display:flex;align-items:center;justify-content:center}
    [aria-checked="true"] > .radio{border-color:var(--c-accent)}
    [aria-checked="true"] > .radio::after{content:"";width:6px;height:6px;border-radius:3px;background:var(--c-accent)}
    .dtxt{flex:1;min-width:0}
    .dtxt b{display:block;font-size:15px;font-weight:600}
    .dtxt small{display:block;margin-top:1px;font-size:12.5px;color:var(--c-fg2);white-space:nowrap;
      overflow:hidden;text-overflow:ellipsis}
    .mx{display:grid;gap:6px;align-items:center}
    .mx .mh{font-size:11px;color:var(--c-fg2);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
    .mx .dayh{grid-column:1 / -1;padding:6px 0 0}
    .mx .mt{font-size:14px}
    .cell{height:44px;display:flex;align-items:center;justify-content:space-between;gap:6px;padding:0 10px;
      border-radius:10px;border:1.5px solid transparent;background:var(--ow-neutral);font-size:14px;min-width:0}
    .cell[aria-checked="true"]{border-color:var(--c-accent);background:var(--ow-soft)}
    .mapnum{display:flex;align-items:center;justify-content:center;width:20px;height:20px;border-radius:50%;
      color:#10261a;font-weight:700;font-size:11px;border:2px solid var(--ow-casing);
      box-shadow:0 1px 3px rgba(0,0,0,.3);cursor:pointer;transition:transform .12s,opacity .12s}
    .mapnum.dim{opacity:.35}
    .mapnum.hl{transform:scale(1.3)}
    @media (hover:hover){
      .lrow:hover,.drow:hover,.cell:hover{background:var(--ow-soft)}
      .btn:hover{filter:brightness(1.06)}
      .col:hover .bar,.rrow:hover,.seg:hover{filter:brightness(1.06)}
    }
    @media (prefers-reduced-motion:reduce){*{transition:none !important;scroll-behavior:auto !important}}
  </style>
</head>
<body>
  <div id="root" class="root">
    <div class="wait" role="status">
      <p>Calcul du plan en cours…</p>
      <div class="sk" style="height:18px;width:55%"></div>
      <div class="sk" style="height:132px"></div>
      <div class="sk" style="height:56px"></div>
      <div class="sk" style="height:104px"></div>
      <div class="sk" style="height:44px"></div>
    </div>
  </div>
  <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"
    integrity="sha256-20nQCchB9co0qIjJZRGuk2/Z9VM+kNiyxNV1lvTlZBo=" crossorigin=""></script>
  <script type="module">
    import { App, applyDocumentTheme, applyHostStyleVariables }
      from "https://unpkg.com/@modelcontextprotocol/ext-apps@0.4.0/app-with-deps";

    const CX_COLORS = {1:"#2dc97a",2:"#8fcc30",3:"#e8c432",4:"#e87a18",5:"#e84118"};
    const CX_WORDS = {1:"facile",2:"modéré",3:"soutenu",4:"exigeant",5:"dangereux"};
    const WEB_PLAN = "__WEB_BASE__/plan";
    const LEGS_META_KEY = "__LEGS_META_KEY__";
    const ALT_LEGS_META_KEY = "__ALT_LEGS_META_KEY__";
    const TILE_URL = "__TILE_URL__";
    const REDUCED = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const LETTERS = "ABC";

    const svg = (d, size, sw) => `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none"
      stroke="currentColor" stroke-width="${sw}" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${d}</svg>`;
    const ICON = {
      warn: s => svg('<path d="M12 4 2.8 20h18.4L12 4z"/><path d="M12 10v4.5M12 17.6v.1"/>', s, 2),
      info: s => svg('<circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 7.6v.1"/>', s, 2),
      expand: s => svg('<path d="M14 4h6v6M10 20H4v-6M20 4l-7 7M4 20l7-7"/>', s, 2.2),
      ext: s => svg('<path d="M8 6h10v10M18 6 6 18"/>', s, 2.2),
      chev: s => svg('<path d="M5 9l7 7 7-7"/>', s, 3),
    };

    // ---- Formatting: French, decimal comma, knots and nautical miles ----
    function escapeHtml(s){
      return String(s).replace(/[&<>"']/g, c=>({
        "&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"
      }[c]));
    }
    const comma = (x, d) => x.toFixed(d).replace(".", ",");
    function fmtTime(iso){
      try{return new Date(iso).toLocaleTimeString("fr-FR",{hour:"2-digit",minute:"2-digit"});}
      catch(e){return iso;}
    }
    // "jeu. 26"
    function fmtDay(iso){
      try{return new Date(iso).toLocaleDateString("fr-FR",{weekday:"short",day:"numeric"});}
      catch(e){return "";}
    }
    // "jeu. 26 nov.", for the labels read aloud
    function fmtDayLong(iso){
      try{return new Date(iso).toLocaleDateString("fr-FR",{weekday:"short",day:"numeric",month:"short"});}
      catch(e){return "";}
    }
    function fmtDur(h){
      if(h==null) return "?";
      // Rounded on the minutes, so 5,995 h reads 6h, not 5h60.
      const total=Math.round(h*60), hh=Math.floor(total/60), mm=total%60;
      return mm>0 ? `${hh}h${String(mm).padStart(2,"0")}` : `${hh}h`;
    }
    // Calendar days between two instants, in the viewer's zone: a 20 h
    // passage lands at "02:27", and the time alone hides that it is the
    // next day.
    function dayShift(a, b){
      const day = iso => { const d = new Date(iso); return new Date(d.getFullYear(), d.getMonth(), d.getDate()); };
      return Math.round((day(b) - day(a)) / 864e5);
    }
    const plusDays = r => { const n = dayShift(r.departure, r.arrival); return n > 0 ? `+${n} j` : ""; };
    const plusDaysSpoken = r => {
      const n = dayShift(r.departure, r.arrival);
      return n === 1 ? " le lendemain" : n > 1 ? ` ${n} jours plus tard` : "";
    };
    function cxLevel(tws){
      if(tws<10)return 1; if(tws<15)return 2; if(tws<20)return 3; if(tws<25)return 4; return 5;
    }
    function range(a, b, fmt){
      if(a == null && b == null) return "?";
      if(a == null || b == null) return fmt(a == null ? b : a);
      const x = fmt(a), y = fmt(b);
      return x === y ? x : `${x}&ndash;${y}`;
    }
    const lvlOf = r => (r.complexity && r.complexity.level) || 3;
    const wordOf = r => (r.complexity && r.complexity.label) || CX_WORDS[lvlOf(r)] || "";

    // ---- One shape for every result ----
    // A run is one departure and its legs: a pinned departure gives one, a
    // sweep one per window. Everything under the choice reads the selected
    // run, so the four displays render through the same code.

    // The routes of a result: the main one, then each alternative the model
    // asked to compare, each with its own runs. Without alternatives, one.
    function routesOf(sc, meta){
      const multi = sc.mode === "multi_window";
      const altLegs = (meta && meta[ALT_LEGS_META_KEY]) || [];
      const main = {label: sc.route_label || "Variante A", pts: routePoints(sc),
        runs: runsOf(sc, meta && meta[LEGS_META_KEY], multi)};
      return [main].concat((sc.alternatives || []).map((a,k)=>({
        label: a.label || `Variante ${String.fromCharCode(66 + k)}`, pts: routePoints(a),
        runs: runsOf(a, altLegs[k], multi),
      })));
    }

    function runsOf(sc, m, multi){
      if(!multi){
        const p = sc.passage || {};
        const cx = sc.complexity || {};
        return [{
          departure: p.departure_time, arrival: p.arrival_time, duration_h: p.duration_h,
          distance_nm: p.distance_nm || 0, model: p.model, complexity: cx, url: sc.openwind_url,
          // What makes the passage hard first, light wind and model notes after.
          warnings: (cx.warnings||[]).map(w=>w.message||w).concat(p.warnings||[]),
          legs: (p.segments||[]).map(s=>({ll:[[s.start.lat, s.start.lon], [s.end.lat, s.end.lon]],
            end_time:s.end_time, tws:s.tws_kn, twa:s.twa_deg, hs:s.hs_m, bs:s.boat_speed_kn,
            cur:s.current_speed_kn, curTo:s.current_direction_to_deg})),
        }];
      }
      // Sweep windows carry no legs: they come in the result's _meta, kept
      // out of the model's context. A host that drops _meta still gets the
      // departures and the route, without per-departure colours or detail.
      const g = m && m.geometry;
      const at = k => m.fields.indexOf(k);
      return (sc.windows||[]).map((w,i)=>{
        const rows = m && m.windows && m.windows[i];
        const legs = g && rows && rows.length === g.length - 1
          ? rows.map((r,j)=>({ll:[g[j], g[j+1]], end_time:r[at("end_time")], tws:r[at("tws_kn")],
              twa:r[at("twa_deg")], hs:r[at("hs_m")], bs:r[at("boat_speed_kn")],
              cur:at("current_kn") < 0 ? null : r[at("current_kn")],
              curTo:at("current_to_deg") < 0 ? null : r[at("current_to_deg")]}))
          : null;
        return {
          departure: w.departure, arrival: w.arrival, duration_h: w.duration_h,
          distance_nm: w.distance_nm || 0, complexity: w.complexity || {}, url: w.openwind_url,
          warnings: difficultyFirst(w), summary: w.conditions_summary || {}, legs,
        };
      });
    }

    // A sweep window's warnings come passage first (light wind, model
    // fallback), then the difficulty. Its notices carry the codes that say
    // which is which, so the difficulty can lead.
    function difficultyFirst(w){
      const notices = w.notices || [];
      if(notices.length !== (w.warnings || []).length) return w.warnings || [];
      const hard = notices.filter(n=>String(n.code).startsWith("complexity."));
      const rest = notices.filter(n=>!String(n.code).startsWith("complexity."));
      return hard.concat(rest).map(n=>n.message);
    }

    function routePoints(sc){
      if(Array.isArray(sc.waypoints) && sc.waypoints.length > 1)
        return sc.waypoints.map(w=>[w.lat, w.lon]);
      // A payload from before ``waypoints``: the segment ends draw the same
      // line, with the 10 nm subdivisions marked as if they were waypoints.
      const segs = (sc.passage && sc.passage.segments) || [];
      if(!segs.length) return null;
      return [[segs[0].start.lat, segs[0].start.lon]].concat(segs.map(s=>[s.end.lat, s.end.lon]));
    }

    // Wind and sea of a run: the sweep's summary, or, for a pinned
    // departure that has none, the lowest and highest of its legs.
    function envelope(r){
      const s = r.summary;
      if(s && (s.tws_max_kn != null || s.hs_max_m != null))
        return {tws:[s.tws_min_kn, s.tws_max_kn], hs:[s.hs_min_m, s.hs_max_m]};
      const legs = r.legs || [];
      const span = k => {
        const v = legs.map(l=>l[k]).filter(x=>x != null);
        return v.length ? [Math.min(...v), Math.max(...v)] : [null, null];
      };
      return {tws: span("tws"), hs: span("hs")};
    }

    // ---- State ----
    // Nothing is picked as the best: the first departure and the first
    // route are selected to start with.
    let SC = null, ROUTES = [], KIND = "A", sel = 0, selRoute = 0, alertsOpen = false;
    // The leg zoomed on in fullscreen, and the display mode drawn.
    let legSel = null, mode = "inline";
    const root = document.getElementById("root");
    // The view declares the modes it can draw; the host offers fullscreen
    // only to a view that declares it (MCP Apps, "Display Modes").
    const app = new App({ name: "OhMyWind Plan", version: "1.0.0" },
      { availableDisplayModes: ["inline", "fullscreen"] });
    // The SDK keeps the host context up to date (initialisation, then every
    // host-context-changed): read it there, never from a copy.
    const host = () => app.getHostContext() || {};

    const runs = () => (ROUTES[selRoute] && ROUTES[selRoute].runs) || [];
    const cur = () => runs()[sel];
    const multiRoute = () => ROUTES.length > 1;
    const canFullscreen = () => (host().availableDisplayModes || []).includes("fullscreen");
    const isFull = () => mode === "fullscreen";

    function maxHeight(){
      const d = host().containerDimensions || {};
      return typeof d.maxHeight === "number" && d.maxHeight > 0 ? d.maxHeight : null;
    }

    // ---- Blocks ----
    function title(){
      const n = runs().length;
      const deps = `${n} départ${n > 1 ? "s" : ""}`;
      if(KIND === "A") return "Plan de passage";
      if(KIND === "B") return `${deps} comparé${n > 1 ? "s" : ""}`;
      if(KIND === "C") return `${ROUTES.length} routes comparées`;
      return `${ROUTES.length} routes, ${deps}`;
    }
    function aside(){
      const route = ROUTES[0];
      if(KIND === "A" || KIND === "B"){
        const r = cur() || route.runs[0];
        const pts = route.pts ? ` · ${route.pts.length} points` : "";
        return r ? `${comma(r.distance_nm, 1)} nm${pts}` : "";
      }
      if(KIND === "C"){
        const r = cur();
        return r ? `départ ${fmtDay(r.departure)} · ${fmtTime(r.departure)}` : "";
      }
      const step = SC.sweep && SC.sweep.interval_hours;
      return step ? `toutes les ${step} h` : "";
    }
    function metaBlock(){
      return (SC.meta_warnings || []).map(m=>
        `<p class="metaw">${ICON.info(14)}<span>${escapeHtml(m)}</span></p>`).join("");
    }

    function ariaRun(r, prefix){
      return `${prefix}Départ ${fmtDayLong(r.departure)} ${fmtTime(r.departure)}, durée ${fmtDur(r.duration_h)}, `
        + `arrivée ${fmtTime(r.arrival)}${plusDaysSpoken(r)}, difficulté ${lvlOf(r)} sur 5, ${wordOf(r)}`;
    }

    // The bars: duration as height, difficulty as colour and number. With
    // several routes, the bars are the chosen route and a dash per other
    // route marks its duration at the same departure.
    function stripBlock(){
      const rs = runs();
      const others = ROUTES.filter((_,k)=>k !== selRoute);
      const max = Math.max(...ROUTES.flatMap(route=>route.runs.map(r=>r.duration_h || 0)), 0.01);
      const legendR = !multiRoute() ? "chiffre : difficulté sur 5"
        : `barres : route ${LETTERS[selRoute]} · tirets : ${others.length > 1 ? "autres routes" : "route " + LETTERS[ROUTES.indexOf(others[0])]}`;
      let lastDay = null;
      const cols = rs.map((r,i)=>{
        const day = fmtDay(r.departure);
        const dayLabel = day !== lastDay ? day : "";
        lastDay = day;
        const on = i === sel;
        const ticks = others.map(o=>{
          const x = o.runs.find(y=>y.departure === r.departure);
          return x ? `<span class="tick" style="--r:${(x.duration_h||0)/max};background:${CX_COLORS[lvlOf(x)]}"></span>` : "";
        }).join("");
        const otherWords = others.map(o=>{
          const x = o.runs.find(y=>y.departure === r.departure);
          return x ? ` ; route ${LETTERS[ROUTES.indexOf(o)]} ${fmtDur(x.duration_h)}, difficulté ${lvlOf(x)} sur 5` : "";
        }).join("");
        const prefix = multiRoute() ? `Route ${LETTERS[selRoute]}, ` : "";
        return `<button type="button" class="col" role="radio" aria-checked="${on}" tabindex="${on ? 0 : -1}"
            data-act="dep" data-i="${i}" aria-label="${escapeHtml(ariaRun(r, prefix) + otherWords)}">
          <span class="day" aria-hidden="true">${escapeHtml(dayLabel)}</span>
          <span class="zone" aria-hidden="true"><span class="bar" style="--r:${(r.duration_h||0)/max};background:${CX_COLORS[lvlOf(r)]}">${lvlOf(r)}</span>${ticks}</span>
          <span class="t" aria-hidden="true">${fmtTime(r.departure)}</span>
        </button>`;
      }).join("");
      return `<div class="legend"><span>Durée par départ</span><span>${legendR}</span></div>
        <div class="strip" role="radiogroup" aria-label="Départs comparés">${cols}</div>`;
    }

    function routeRowsBlock(){
      return `<div class="routes" role="radiogroup" aria-label="Routes comparées">${ROUTES.map((route,j)=>{
        const r = route.runs[0];
        if(!r) return "";
        const on = j === selRoute;
        const plus = plusDays(r);
        return `<button type="button" class="rrow" role="radio" aria-checked="${on}" tabindex="${on ? 0 : -1}"
            data-act="route" data-j="${j}" aria-label="${escapeHtml(`Route ${LETTERS[j]}, ${route.label}, ${comma(r.distance_nm,1)} milles, ` + ariaRun(r, ""))}">
          <span class="chip" aria-hidden="true">${LETTERS[j]}</span>
          <span class="rtxt" aria-hidden="true"><b>${escapeHtml(route.label)}</b>
            <small>${comma(r.distance_nm,1)} nm · ${fmtDur(r.duration_h)} · arrivée ${fmtTime(r.arrival)}${plus ? " " + plus : ""}</small></span>
          <span class="lvl" aria-hidden="true" style="background:${CX_COLORS[lvlOf(r)]}">${lvlOf(r)}</span>
        </button>`;
      }).join("")}</div>`;
    }

    function segmentsBlock(){
      return `<div class="segs${ROUTES.length > 2 ? " three" : ""}" role="radiogroup" aria-label="Routes comparées">${ROUTES.map((route,j)=>{
        const on = j === selRoute;
        const r = route.runs[0];
        const nm = r ? `${comma(r.distance_nm,1)} nm` : "";
        return `<button type="button" class="seg" role="radio" aria-checked="${on}" tabindex="${on ? 0 : -1}"
            data-act="route" data-j="${j}" aria-label="${escapeHtml(`Route ${LETTERS[j]}, ${route.label}${r ? ", " + comma(r.distance_nm,1) + " milles" : ""}`)}">
          <span class="chip" aria-hidden="true">${LETTERS[j]}</span>
          <span class="rtxt" aria-hidden="true"><b>${escapeHtml(route.label)}</b><small>${nm}</small></span>
        </button>`;
      }).join("")}</div>`;
    }

    function choiceBlock(){
      if(KIND === "B") return stripBlock();
      if(KIND === "C") return routeRowsBlock();
      if(KIND === "D") return segmentsBlock() + stripBlock();
      return "";
    }

    function summaryBlock(){
      const r = cur();
      if(!r) return "";
      const lvl = lvlOf(r), c = CX_COLORS[lvl];
      const letter = LETTERS[selRoute];
      const what = KIND === "C" ? `${letter} · ${escapeHtml(ROUTES[selRoute].label)}`
        : `Départ ${KIND === "D" ? letter + " · " : ""}${fmtDay(r.departure)} · ${fmtTime(r.departure)}`;
      const env = envelope(r);
      const plus = plusDays(r);
      const v = (l, val, unit) => `<div><div class="l">${l}</div><div class="v">${val}${unit ? `<span class="u"> ${unit}</span>` : ""}</div></div>`;
      return `<div class="sumhead"><div class="what">${what}</div>
          <span class="badge" style="background:${c}26;border-color:${c}66"><i style="background:${c}"></i>${lvl}/5 · ${escapeHtml(wordOf(r))}</span></div>
        <div class="vals">
          ${v("Durée", fmtDur(r.duration_h))}
          ${v("Arrivée", fmtTime(r.arrival), plus)}
          ${v("Vent", range(env.tws[0], env.tws[1], x=>String(Math.round(x))), "kn")}
          ${v("Mer", range(env.hs[0], env.hs[1], x=>comma(x,1)), "m")}
        </div>`;
    }

    // Case D: the other routes at the same departure, one line each.
    function compareBlock(){
      if(KIND !== "D") return "";
      const r = cur();
      if(!r) return "";
      return ROUTES.map((route,j)=>{
        if(j === selRoute) return "";
        const x = route.runs.find(y=>y.departure === r.departure);
        if(!x) return "";
        return `<div class="cmp"><span class="who">${LETTERS[j]} · ${escapeHtml(route.label)}</span><span class="when">au même départ&nbsp;: ${fmtDur(x.duration_h)}</span>
          <span class="lvl sm" style="background:${CX_COLORS[lvlOf(x)]}" aria-label="difficulté ${lvlOf(x)} sur 5">${lvlOf(x)}</span></div>`;
      }).join("");
    }

    // The hardest alert shows; the others unfold in place of the mini-map.
    function alertBlock(){
      const r = cur();
      if(!r) return "";
      const list = r.warnings || [];
      if(!list.length) return `<div class="alert none">Aucune alerte sur ce départ.</div>`;
      const red = lvlOf(r) >= 5 ? " red" : "";
      if(list.length === 1)
        return `<div class="alert${red}" role="note">${ICON.warn(16)}<span class="txt"><span>${escapeHtml(list[0])}</span></span></div>`;
      const shown = alertsOpen ? list : list.slice(0, 1);
      return `<button type="button" class="alert${red}" data-act="alerts" aria-expanded="${alertsOpen}"
          aria-label="${alertsOpen ? "Replier les alertes" : `Voir les ${list.length} alertes de ce départ`}">
        ${ICON.warn(16)}<span class="txt">${shown.map(w=>`<span>${escapeHtml(w)}</span>`).join("")}</span>
        <span class="more" aria-hidden="true">${alertsOpen ? "" : "+" + (list.length - 1)}${ICON.chev(10)}</span>
      </button>`;
    }

    function remindText(){
      const r = cur();
      if(multiRoute()) return "Tracés proposés par l'assistant&nbsp;: à vérifier sur la carte.";
      if(r && !(r.legs && r.legs.length))
        return "Tracé proposé par l'assistant, le même pour tous les départs&nbsp;: à vérifier sur la carte.";
      return "Tracé proposé par l'assistant&nbsp;: à vérifier sur la carte.";
    }

    function mapBlock(){
      const has = typeof L !== "undefined" && ROUTES.some(route=>route.pts);
      const label = multiRoute() ? `Carte des ${ROUTES.length} routes proposées` : "Carte du tracé proposé";
      const inner = `<div class="map" id="ow-map" role="img" aria-label="${label}"></div>`;
      const slot = !has ? "" : canFullscreen()
        ? `<div class="minimap" role="button" tabindex="0" data-act="full" aria-label="Voir la carte et le détail en plein écran">${inner}<span class="expand" aria-hidden="true">${ICON.expand(13)}</span></div>`
        : `<div class="minimap">${inner}</div>`;
      return `<div class="mapcol"><div class="mapslot">${slot}</div>
        <p class="remind" id="ow-remind">${ICON.warn(14)}<span>${remindText()}</span></p></div>`;
    }

    function actionsBlock(){
      const open = `<button type="button" class="btn${canFullscreen() ? "" : " primary"}" data-act="open">Ouvrir OhMyWind${ICON.ext(14)}</button>`;
      return canFullscreen()
        ? `<button type="button" class="btn primary" data-act="full">${ICON.expand(15)}Détail et carte</button>${open}`
        : open;
    }

    function renderInline(){
      const r = cur();
      root.innerHTML = `<article class="card kind-${KIND}${alertsOpen ? " alerts-open" : ""}" aria-label="Plan de passage OhMyWind">
        <div class="colL">
          <header class="head"><h2>${title()}</h2><span class="aside" id="ow-aside">${aside()}</span></header>
          ${metaBlock()}
          ${KIND === "A" ? "" : `<div id="ow-choice">${choiceBlock()}</div>`}
          ${r ? `<section class="sum" id="ow-sum" aria-live="polite">${summaryBlock()}${compareBlock()}</section>`
              : `<p class="empty">Aucun départ à comparer pour ces dates.</p>`}
        </div>
        <div class="colR">
          ${r ? `<div class="alertbox" id="ow-alert">${alertBlock()}</div>` : ""}
          ${mapBlock()}
        </div>
        <div class="actions">${actionsBlock()}</div>
      </article>`;
      keepSelectedInView(false);
    }

    // ---- Fullscreen blocks ----
    const SAIL = {pres:"Près",travers:"Travers",largue:"Largue",portant:"Portant"};
    function pointOfSail(twa){
      const a = Math.abs(twa); // already 0..180 from server
      if(a<60)return "Près"; if(a<100)return "Travers";
      if(a<150)return "Largue"; return "Portant";
    }
    // The sweep says which point of sail dominates; a pinned departure has
    // only its legs, so the most frequent one among them.
    function sailOf(r){
      const k = r.summary && r.summary.predominant_sail_angle;
      if(k) return SAIL[k] || k;
      const n = {};
      (r.legs || []).forEach(l=>{ if(l.twa != null){ const p = pointOfSail(l.twa); n[p] = (n[p] || 0) + 1; } });
      const best = Object.keys(n).sort((a,b)=>n[b] - n[a])[0];
      return best || "";
    }

    function alertsFull(){
      const r = cur();
      const list = r.warnings || [];
      if(!list.length) return `<div class="alert none">Aucune alerte sur ce départ.</div>`;
      return `<h3 class="sec">${list.length} alerte${list.length > 1 ? "s" : ""}</h3>
        <div class="alerts${lvlOf(r) >= 5 ? " red" : ""}" role="note">${list.map(w=>
          `<div>${ICON.warn(16)}<span>${escapeHtml(w)}</span></div>`).join("")}</div>`;
    }

    function noticeFull(){
      return `<div class="notice" role="note">${ICON.warn(16)}<span><strong>Tracé proposé par l'assistant, pas par OhMyWind.</strong>
        Vérifiez caps, îles, hauts-fonds et détours sur la carte.</span></div>`;
    }

    // One row per leg; a row or its number on the map zooms on the leg.
    // The current gets a column only where it matters (0,3 kn, as
    // everywhere in OhMyWind): most Mediterranean legs never show it.
    function legsFull(){
      const legs = cur().legs;
      if(!legs || !legs.length) return "";
      const showCur = legs.some(l=>l.cur != null && l.cur >= 0.3);
      const n = legs.length;
      const rows = legs.map((l,k)=>{
        const c = CX_COLORS[cxLevel(l.tws||0)];
        const tws = l.tws != null ? Math.round(l.tws) : "?";
        return `<button type="button" class="lrow" data-act="leg" data-k="${k}" aria-pressed="${legSel === k}"
            aria-label="Tronçon ${k + 1}, ${tws} nœuds, voir sur la carte">
          <span class="num" aria-hidden="true" style="background:${c}">${k + 1}</span>
          <span>${fmtTime(l.end_time)}</span>
          <span>${l.twa != null ? pointOfSail(l.twa) : "?"}</span>
          <span class="ra">${tws}</span>
          <span class="ra">${l.hs != null ? comma(l.hs, 1) : "?"}</span>
          <span class="ra">${l.bs != null ? comma(l.bs, 1) : "?"}</span>
          ${showCur ? `<span class="ra">${l.cur != null ? comma(l.cur, 1) : "?"}${l.cur != null && l.curTo != null
            ? `<span class="curarr" style="transform:rotate(${l.curTo}deg)" aria-label="vers ${Math.round(l.curTo)}°">↑</span>` : ""}</span>` : ""}
        </button>`;
      }).join("");
      return `<h3 class="sec">${n} tronçon${n > 1 ? "s" : ""} · touchez une ligne pour la voir sur la carte</h3>
        ${showCur ? `<p class="sail" style="margin:0">Vent, vitesse et courant en kn, mer en m.</p>` : ""}
        <div class="legs${showCur ? " cur" : ""}">
          <div class="lhead" aria-hidden="true"><span></span><span>Fin</span><span>Allure</span>${showCur
            ? `<span class="ra">Vent</span><span class="ra">Mer</span><span class="ra">Vit.</span><span class="ra">Cour.</span>`
            : `<span class="ra">Vent kn</span><span class="ra">Mer m</span><span class="ra">Vit. kn</span>`}</div>
          ${rows}
        </div>`;
    }

    // Every departure, two lines each, a heading per day. With several
    // routes, a table: a column per route, the duration and difficulty in
    // each cell, the cell picks route and departure at once.
    function departuresFull(){
      if(KIND === "D") return matrixFull();
      if(KIND !== "B" || runs().length < 2) return "";
      let lastDay = null;
      const rows = runs().map((r,i)=>{
        const day = fmtDayLong(r.departure);
        const head = day !== lastDay ? `<div class="dayh" aria-hidden="true">${escapeHtml(day)}</div>` : "";
        lastDay = day;
        const env = envelope(r), plus = plusDays(r), on = i === sel;
        const sail = sailOf(r);
        return `${head}<button type="button" class="drow" role="radio" aria-checked="${on}" tabindex="${on ? 0 : -1}"
            data-act="dep" data-i="${i}" data-top="1" aria-label="${escapeHtml(ariaRun(r, ""))}">
          <span class="radio" aria-hidden="true"></span>
          <span class="dtxt" aria-hidden="true"><b>${fmtTime(r.departure)} → ${fmtTime(r.arrival)}${plus ? " " + plus : ""}</b>
            <small>${fmtDur(r.duration_h)}${sail ? " · " + escapeHtml(sail) : ""} · ${range(env.tws[0], env.tws[1], x=>String(Math.round(x)))} kn · ${range(env.hs[0], env.hs[1], x=>comma(x,1))} m</small></span>
          <span class="lvl" aria-hidden="true" style="width:24px;height:24px;border-radius:12px;background:${CX_COLORS[lvlOf(r)]}">${lvlOf(r)}</span>
        </button>`;
      }).join("");
      return `<h3 class="sec">Tous les départs</h3><div role="radiogroup" aria-label="Tous les départs">${rows}</div>`;
    }

    function matrixFull(){
      const deps = [...new Set(ROUTES.flatMap(route=>route.runs.map(x=>x.departure)))].sort();
      const cols = `52px repeat(${ROUTES.length}, minmax(0,1fr))`;
      let lastDay = null;
      const body = deps.map(d=>{
        const day = fmtDayLong(d);
        const head = day !== lastDay ? `<div class="dayh" aria-hidden="true">${escapeHtml(day)}</div>` : "";
        lastDay = day;
        const cells = ROUTES.map((route,j)=>{
          const i = route.runs.findIndex(x=>x.departure === d);
          if(i < 0) return `<span></span>`;
          const r = route.runs[i], on = j === selRoute && i === sel;
          return `<button type="button" class="cell" role="radio" aria-checked="${on}" tabindex="${on ? 0 : -1}"
              data-act="cell" data-j="${j}" data-i="${i}" data-top="1"
              aria-label="${escapeHtml(ariaRun(r, `Route ${LETTERS[j]}, `))}">
            <span>${fmtDur(r.duration_h)}</span><span class="lvl sm" style="background:${CX_COLORS[lvlOf(r)]}">${lvlOf(r)}</span></button>`;
        }).join("");
        return `${head}<span class="mt">${fmtTime(d)}</span>${cells}`;
      }).join("");
      return `<h3 class="sec">Tous les départs, par route</h3>
        <div class="mx" role="radiogroup" aria-label="Départs par route" style="grid-template-columns:${cols}">
          <span></span>${ROUTES.map((route,j)=>`<span class="mh">${LETTERS[j]} · ${escapeHtml(route.label)}</span>`).join("")}
          ${body}
        </div>`;
    }

    function panelFull(){
      const r = cur();
      if(!r) return `${choiceBlock()}<p class="empty">Aucun départ à comparer pour ces dates.</p>`;
      const sail = sailOf(r);
      return `${KIND === "A" ? "" : `<div id="ow-choice">${choiceBlock()}</div>`}
        <section class="sum" aria-live="polite">${summaryBlock()}${sail ? `<p class="sail">Allure dominante&nbsp;: ${escapeHtml(sail)}</p>` : ""}${compareBlock()}</section>
        ${alertsFull()}
        ${noticeFull()}
        ${legsFull()}
        ${departuresFull()}`;
    }

    function legBackLabel(){
      return legSel == null ? "" : `Tronçon ${legSel + 1} · voir tout le tracé`;
    }

    function renderFull(){
      const label = multiRoute() ? `Carte des ${ROUTES.length} routes proposées` : "Carte du tracé proposé";
      root.innerHTML = `<div class="fs kind-${KIND}" aria-label="Plan de passage OhMyWind, détail">
        <div class="fsmap">${typeof L !== "undefined" ? `<div class="map" id="ow-map" role="img" aria-label="${label}"></div>` : ""}
          <button type="button" class="legback" data-act="legall" hidden></button></div>
        <div class="fspanel" id="ow-panel">${panelFull()}</div>
        <div class="fsbar"><button type="button" class="btn primary" data-act="open">Modifier dans OhMyWind${ICON.ext(14)}</button></div>
      </div>`;
      keepSelectedInView(false);
    }

    // After a pick: rewrite what depends on it, keep the map and its tiles,
    // the strip's scroll position and the keyboard focus.
    function update(toTop){
      if(isFull()) return updateFull(toTop);
      const card = root.querySelector(".card");
      if(!card) return;
      const focusAct = document.activeElement && document.activeElement.dataset
        ? document.activeElement.dataset.act : null;
      const strip = root.querySelector(".strip");
      const left = strip ? strip.scrollLeft : 0;
      const choice = document.getElementById("ow-choice");
      if(choice) choice.innerHTML = choiceBlock();
      const s2 = root.querySelector(".strip");
      if(s2) s2.scrollLeft = left;
      const sum = document.getElementById("ow-sum");
      if(sum) sum.innerHTML = summaryBlock() + compareBlock();
      const alert = document.getElementById("ow-alert");
      if(alert) alert.innerHTML = alertBlock();
      document.getElementById("ow-aside").textContent = aside();
      const remind = document.getElementById("ow-remind");
      if(remind) remind.querySelector("span").innerHTML = remindText();
      card.classList.toggle("alerts-open", alertsOpen);
      if(mapApi) mapApi.show();
      if(focusAct === "dep" || focusAct === "route"){
        const next = root.querySelector(`[data-act="${focusAct}"][aria-checked="true"]`);
        if(next) next.focus({preventScroll:true});
      } else if(focusAct === "alerts"){
        const a = root.querySelector('[data-act="alerts"]');
        if(a) a.focus({preventScroll:true});
      }
      keepSelectedInView(true);
      fitHeight();
    }

    function updateFull(toTop){
      const panel = document.getElementById("ow-panel");
      if(!panel) return;
      const focus = document.activeElement && document.activeElement.dataset ? document.activeElement.dataset : {};
      const top = panel.scrollTop;
      const strip = panel.querySelector(".strip");
      const left = strip ? strip.scrollLeft : 0;
      panel.innerHTML = panelFull();
      const s2 = panel.querySelector(".strip");
      if(s2) s2.scrollLeft = left;
      panel.scrollTop = toTop ? 0 : top;
      if(mapApi) mapApi.show();
      const back = root.querySelector(".legback");
      if(back){ back.hidden = legSel == null; back.textContent = legBackLabel(); }
      if(focus.act && !toTop){
        const q = focus.act === "leg" ? `[data-act="leg"][data-k="${focus.k}"]`
          : `[data-act="${focus.act}"][aria-checked="true"]`;
        const next = panel.querySelector(q);
        if(next) next.focus({preventScroll:true});
      }
      keepSelectedInView(true);
    }

    // Columns are 36 px at least: beyond what the width holds (nine at
    // 390 px) the strip scrolls sideways, faded on the right until its end.
    // Bring the chosen departure into view, without scrolling anything else.
    function keepSelectedInView(smooth){
      const strip = root.querySelector(".strip");
      if(!strip) return;
      strip.classList.toggle("scroll", strip.scrollWidth > strip.clientWidth + 1);
      const col = strip.querySelector('[aria-checked="true"]');
      const atEnd = ()=>strip.classList.toggle("at-end", strip.scrollLeft + strip.clientWidth >= strip.scrollWidth - 2);
      strip.onscroll = atEnd;
      if(col){
        const l = col.offsetLeft - strip.offsetLeft, w = col.offsetWidth;
        if(l < strip.scrollLeft || l + w > strip.scrollLeft + strip.clientWidth)
          strip.scrollTo({left: Math.max(0, l - (strip.clientWidth - w) / 2), behavior: smooth && !REDUCED ? "smooth" : "auto"});
      }
      atEnd();
    }

    // The host caps the height (undocumented): past the cap, the mini-map
    // goes first (its reminder stays), then the strip shrinks.
    function fitHeight(){
      const card = root.querySelector(".card");
      if(!card || isFull()) return;
      card.classList.remove("nomap", "shortbars");
      const max = maxHeight();
      if(!max) return;
      const tall = ()=>document.body.getBoundingClientRect().height > max;
      if(tall()) card.classList.add("nomap");
      if(tall()) card.classList.add("shortbars");
      if(mapApi) mapApi.refit();
    }

    // A new width (rotation, the side panel resized) changes what the strip
    // holds and how tall the view is. Height changes are the host following
    // the view, nothing to redo.
    let lastWidth = innerWidth;
    addEventListener("resize", ()=>{
      if(innerWidth === lastWidth) return;
      lastWidth = innerWidth;
      keepSelectedInView(false);
      fitHeight();
    });

    // ---- Picks ----
    // A new pick in fullscreen leaves the zoomed leg: back to the whole route.
    function unzoom(had){ if(had != null && mapApi && mapApi.focusLeg) mapApi.focusLeg(null); }
    function pickDeparture(i, toTop){
      if(i === sel || !runs()[i]) return;
      const had = legSel;
      sel = i; alertsOpen = false; legSel = null;
      update(toTop);
      unzoom(had);
    }
    // Another route keeps the departure time when that route has it.
    function pickRoute(j, toTop){
      if(j === selRoute || !ROUTES[j]) return;
      const dep = cur() && cur().departure;
      selRoute = j;
      const k = runs().findIndex(r=>r.departure === dep);
      sel = k >= 0 ? k : Math.min(sel, Math.max(runs().length - 1, 0));
      const had = legSel;
      alertsOpen = false; legSel = null;
      update(toTop);
      unzoom(had);
    }
    // A table cell: its route and its departure at once.
    function pickCell(j, i){
      if(!ROUTES[j] || !ROUTES[j].runs[i] || (j === selRoute && i === sel)) return;
      const had = legSel;
      selRoute = j; sel = i; alertsOpen = false; legSel = null;
      update(true);
      unzoom(had);
    }
    // A leg in fullscreen: zoom on it, light its row; again, or "voir tout
    // le tracé", back to the whole route.
    function pickLeg(k){
      legSel = legSel === k ? null : k;
      if(mapApi && mapApi.focusLeg) mapApi.focusLeg(legSel);
      root.querySelectorAll('[data-act="leg"]').forEach(b=>b.setAttribute("aria-pressed", String(Number(b.dataset.k) === legSel)));
      const back = root.querySelector(".legback");
      if(back){ back.hidden = legSel == null; back.textContent = legBackLabel(); }
    }

    function openUrl(url){
      // Sandboxed iframes silently drop window.open / target=_blank without
      // `allow-popups`. The MCP Apps spec exposes a host-mediated open via
      // app.openLink: works even inside a strict sandbox.
      if(!url) return;
      app.openLink({ url }).catch(err => {
        console.error('[ohmywind] openLink failed', err);
        try { window.open(url, '_blank', 'noopener'); } catch(e) {}
      });
    }

    root.addEventListener("click", e=>{
      const t = e.target.closest && e.target.closest("[data-act]");
      if(!t) return;
      const act = t.dataset.act;
      if(act === "dep") pickDeparture(Number(t.dataset.i), !!t.dataset.top);
      else if(act === "route") pickRoute(Number(t.dataset.j));
      else if(act === "cell") pickCell(Number(t.dataset.j), Number(t.dataset.i));
      else if(act === "leg") pickLeg(Number(t.dataset.k));
      else if(act === "legall") pickLeg(legSel);
      else if(act === "alerts"){ alertsOpen = !alertsOpen; update(); }
      else if(act === "open"){ const r = cur(); openUrl((r && r.url) || SC && SC.openwind_url || WEB_PLAN); }
      else if(act === "home") openUrl(WEB_PLAN);
      else if(act === "full") openFullscreen();
    });
    // Radio groups: arrows move the choice, Home and End jump to the ends.
    root.addEventListener("keydown", e=>{
      const t = e.target;
      if(t.dataset && t.dataset.act === "full" && (e.key === "Enter" || e.key === " ")){
        e.preventDefault(); openFullscreen(); return;
      }
      if(!t.getAttribute || t.getAttribute("role") !== "radio") return;
      const group = [...t.closest('[role="radiogroup"]').querySelectorAll('[role="radio"]')];
      const k = group.indexOf(t);
      let n = null;
      if(e.key === "ArrowRight" || e.key === "ArrowDown") n = Math.min(k + 1, group.length - 1);
      else if(e.key === "ArrowLeft" || e.key === "ArrowUp") n = Math.max(k - 1, 0);
      else if(e.key === "Home") n = 0;
      else if(e.key === "End") n = group.length - 1;
      if(n == null || n === k) return;
      e.preventDefault();
      group[n].click();
    });

    // Asked from inside the click, as the host wants a user gesture. A
    // host that declines answers with the mode it keeps: nothing changes.
    function openFullscreen(){
      if(!canFullscreen()) return;
      app.requestDisplayMode({ mode: "fullscreen" })
        .then(r=>{ if(r && r.mode) setMode(r.mode); })
        .catch(e=>console.error('[ohmywind] fullscreen refused', e));
    }

    // Draw the view for a display mode, keeping every pick. The host's bar
    // closes the fullscreen; the choice made there stays in the chat.
    function setMode(m){
      if(!m || m === mode) return;
      mode = m;
      legSel = null;
      if(SC && ROUTES.length) renderView();
    }

    // ---- Route map ----
    // Draws the polylines the model sent, so the user sees what the figures
    // were computed along and can catch a leg drawn wrong. Leaflet and the
    // tiles come from the two origins the resource's CSP declares: if the
    // host drops Leaflet the plan renders without a map, if it drops only
    // the tiles the route is drawn on a plain sea background. In the chat
    // the map is inert: no drag, no zoom, no buttons, no pointer events.
    // In fullscreen it is live: one finger drags, two pinch, each leg has
    // its number, and a leg can be zoomed on.
    let map = null, mapObserver = null, mapApi = null;

    function teardownMap(){
      if(mapObserver){ mapObserver.disconnect(); mapObserver = null; }
      if(map){ map.remove(); map = null; }
      mapApi = null;
    }

    function buildMap(el, live){
      const all = ROUTES.filter(route=>route.pts);
      if(!el || !all.length) return;
      const tok = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
      // Frame every route compared, so switching route keeps the view.
      const bounds = L.latLngBounds([].concat(...all.map(route=>route.pts)));
      // Room for the departure and arrival labels: the computer layout's
      // map, not the phone's strip of map.
      const wide = () => el.clientWidth >= 280 && el.clientHeight >= 180;
      map = L.map(el, live
        ? {zoomControl:false, zoomSnap:.25, maxZoom:16, maxBounds:bounds.pad(1),
           fadeAnimation:!REDUCED, zoomAnimation:!REDUCED}
        : {zoomControl:false, dragging:false, touchZoom:false, doubleClickZoom:false,
           scrollWheelZoom:false, boxZoom:false, keyboard:false, inertia:false, zoomSnap:.25,
           maxZoom:16, fadeAnimation:!REDUCED, zoomAnimation:false});
      map.attributionControl.setPrefix(false);
      L.tileLayer(TILE_URL, {maxZoom:16,
        attribution:'© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'}).addTo(map);
      const layer = L.layerGroup().addTo(map);
      let ends = [], segs = [];

      function fit(animate){
        if(!el.clientWidth) return;
        const p = wide() ? 28 : 12;
        map.fitBounds(bounds, {padding:[p, p], animate:!!animate && !REDUCED});
      }
      const chip = (latlng, text, on) => L.marker(latlng, {keyboard:false, interactive:false,
        icon:L.divIcon({className:'ow-icon', iconSize:[18,18], iconAnchor:[9,9],
          html:`<div class="mchip${on ? " on" : ""}">${text}</div>`})});

      // Redraw the routes for the current pick: the chosen one coloured by
      // the wind of each leg (one colour without legs), the others as grey
      // dashes, each named by its letter when there are several.
      function show(){
        layer.clearLayers();
        const casing = tok('--ow-casing'), accent = tok('--c-accent'), ink = tok('--ow-ink');
        const run = cur();
        ROUTES.forEach((route,k)=>{
          if(k === selRoute || !route.pts) return;
          L.polyline(route.pts, {color:ink, weight:2.5, opacity:.8, dashArray:'5 5', interactive:false}).addTo(layer);
        });
        const route = ROUTES[selRoute];
        if(route && route.pts){
          const legs = run && run.legs;
          segs = [];
          if(legs && legs.length){
            const halos = legs.map(l=>L.polyline(l.ll, {color:casing, weight:7, opacity:.95, lineCap:'round', interactive:false}).addTo(layer));
            segs = legs.map((l,i)=>({ll:l.ll, halo:halos[i],
              line:L.polyline(l.ll, {color:CX_COLORS[cxLevel(l.tws||0)], weight:4, lineCap:'round', interactive:live}).addTo(layer)}));
          } else {
            L.polyline(route.pts, {color:casing, weight:7, opacity:.95, lineCap:'round', lineJoin:'round', interactive:false}).addTo(layer);
            L.polyline(route.pts, {color:accent, weight:4, lineCap:'round', lineJoin:'round', interactive:false}).addTo(layer);
          }
        }
        // Fullscreen: the waypoints as sent, and a number per leg, the
        // same as its row in the table.
        if(live && route && route.pts) route.pts.slice(1, -1).forEach(p=>
          L.circleMarker(p, {radius:3.5, color:ink, weight:1.5, fillColor:'#ffffff', fillOpacity:1, interactive:false}).addTo(layer));
        if(live) segs.forEach((s,i)=>{
          const c = CX_COLORS[cxLevel((run.legs[i] && run.legs[i].tws) || 0)];
          const mid = [(s.ll[0][0]+s.ll[1][0])/2, (s.ll[0][1]+s.ll[1][1])/2];
          s.bubble = L.marker(mid, {keyboard:false, icon:L.divIcon({className:'ow-icon', iconSize:[20,20],
            iconAnchor:[10,10], html:`<div class="mapnum" style="background:${c}">${i+1}</div>`})}).addTo(layer);
          [s.line, s.bubble].forEach(l=>l.on('click', ()=>pickLeg(i)));
        });
        if(multiRoute()) ROUTES.forEach((route,k)=>{
          if(!route.pts) return;
          chip(route.pts[Math.floor((route.pts.length - 1) / 2)], LETTERS[k], k === selRoute).addTo(layer);
        });
        if(route && route.pts){
          const a = route.pts[0], b = route.pts[route.pts.length - 1];
          ends = [
            L.circleMarker(a, {radius:5, color:accent, weight:3, fillColor:'#ffffff', fillOpacity:1, interactive:false}),
            L.circleMarker(b, {radius:5, color:'#ffffff', weight:2, fillColor:accent, fillOpacity:1, interactive:false}),
          ];
          ends.forEach(m=>m.addTo(layer));
          if(wide() && run){
            const plus = plusDays(run);
            ends[0].bindTooltip(`Dép. ${fmtTime(run.departure)}`, {permanent:true, direction:'right', offset:[8,0], className:'ow-tip'});
            ends[1].bindTooltip(`Arr. ${fmtTime(run.arrival)}${plus ? " " + plus : ""}`, {permanent:true, direction:'right', offset:[8,0], className:'ow-tip'});
            placeLabels();
          }
        }
        if(live){ highlight(legSel); declutter(); }
      }

      // Short legs crowd their numbers together at the overview zoom: show a
      // number only when it clears the last one shown. Zooming in brings the
      // others back.
      function declutter(){
        let last = null;
        segs.forEach((s,i)=>{
          const node = s.bubble && s.bubble.getElement();
          if(!node) return;
          const pt = map.latLngToContainerPoint(s.bubble.getLatLng());
          const show = i === legSel || !last || pt.distanceTo(last) >= 24;
          node.style.visibility = show ? '' : 'hidden';
          if(show) last = pt;
        });
      }
      // One leg lit, the others faded; none: all as drawn.
      function highlight(i){
        segs.forEach((s,j)=>{
          const on = i == null || i === j;
          s.line.setStyle({opacity:on ? 1 : .3, weight:i === j ? 7 : 4});
          s.halo.setStyle({opacity:on ? .95 : .3, weight:i === j ? 11 : 7});
          const b = s.bubble && s.bubble.getElement() && s.bubble.getElement().querySelector('.mapnum');
          if(b){ b.classList.toggle('dim', !on); b.classList.toggle('hl', i === j); }
          if(i === j){ s.halo.bringToFront(); s.line.bringToFront(); }
          if(s.bubble) s.bubble.setZIndexOffset(i === j ? 1000 : 0);
        });
        ends.forEach(m=>m.bringToFront());
      }
      function focusLeg(i){
        highlight(i);
        if(i == null || !segs[i]){ fit(true); return; }
        map.flyToBounds(L.latLngBounds(segs[i].ll), {padding:[48,48], maxZoom:13,
          animate:!REDUCED, duration:.6});
      }

      // The two labels stay inside the frame: each one points to the side of
      // the map with more room, then slides back in if it still overflows.
      function placeLabels(){
        const size = map.getSize();
        if(!size.x) return;
        const frame = el.getBoundingClientRect();
        const view = map.getBounds();
        ends.forEach(m=>{
          const tip = m.getTooltip();
          if(!tip) return;
          // An end out of view (zoomed on a leg) keeps no label at the edge.
          const out = !view.contains(m.getLatLng());
          if(tip.getElement()) tip.getElement().style.visibility = out ? 'hidden' : '';
          if(out) return;
          const right = map.latLngToContainerPoint(m.getLatLng()).x < size.x / 2;
          tip.options.direction = right ? 'right' : 'left';
          tip.options.offset = L.point(right ? 8 : -8, 0);
          tip.update();
          const node = tip.getElement();
          if(!node) return;
          const box = node.getBoundingClientRect(), pad = 4;
          const dx = Math.max(0, frame.left + pad - box.left) - Math.max(0, box.right - frame.right + pad);
          const dy = Math.max(0, frame.top + pad - box.top) - Math.max(0, box.bottom - frame.bottom + pad);
          if(dx || dy){ tip.options.offset = tip.options.offset.add([dx, dy]); tip.update(); }
        });
      }

      fit();
      show();
      // Hosts size the iframe after the first paint, and the layout moves
      // the map between widths: refit on every size change.
      mapObserver = new ResizeObserver(()=>{
        if(!map || !el.clientWidth) return;
        map.invalidateSize();
        if(live && legSel != null && segs[legSel]) map.fitBounds(L.latLngBounds(segs[legSel].ll), {padding:[48,48], maxZoom:13});
        else fit();
        show();
      });
      if(live) map.on('zoomend moveend', ()=>{ declutter(); placeLabels(); });
      mapObserver.observe(el);
      // Leaflet stops click propagation on its controls, so catch the
      // attribution link on the way down and open it through the host.
      el.addEventListener('click', e=>{
        const a = e.target.closest && e.target.closest('.leaflet-control-attribution a');
        if(a){ e.preventDefault(); openUrl(a.href); }
      }, true);

      mapApi = {show, focusLeg, refit: ()=>{ map.invalidateSize(); fit(); }};
    }

    // ---- Results ----
    // The text the tool sent back, without the prefix the MCP server puts in
    // front of an exception's message.
    function toolText(result){
      const blocks = (result && Array.isArray(result.content)) ? result.content : [];
      return blocks.filter(b=>b && b.type === "text" && b.text).map(b=>b.text).join(" ")
        .replace(/^Error executing tool [A-Za-z_]+: /, "").trim();
    }

    // The plan: structuredContent, or, from a host that forwards only the
    // text block, the same JSON read back from it (the tool writes one as the
    // other, see _tool_result).
    function planOf(result){
      if(!result || result.isError) return null;
      let sc = result.structuredContent;
      if(!sc){
        try { sc = JSON.parse(toolText(result)); } catch(e) { sc = null; }
      }
      if(!sc || typeof sc !== "object") return null;
      return (sc.mode === "multi_window" || sc.passage) ? sc : null;
    }

    // The tool failed, was cancelled, or the host sent nothing to draw: say
    // so, and leave the way to the app. The message comes from the tool,
    // written for the model: two lines at most, the rest in its title.
    function renderFailure(lead, message){
      teardownMap();
      ROUTES = [];
      root.innerHTML = `<div class="failed" role="status">
          <h2>Plan indisponible</h2>
          <p>${escapeHtml(lead)}</p>
          ${message ? `<p class="errmsg" lang="en" title="${escapeHtml(message)}">${escapeHtml(message)}</p>` : ""}
          <button type="button" class="btn primary" data-act="home">Ouvrir OhMyWind${ICON.ext(14)}</button>
        </div>`;
    }

    function render(result){
      const sc = planOf(result);
      if(!sc){
        renderFailure("Le calcul n'a pas abouti. L'assistant peut réessayer en corrigeant sa demande.",
          toolText(result));
        return;
      }
      SC = sc;
      try {
        ROUTES = routesOf(sc, result._meta);
        const multi = sc.mode === "multi_window";
        KIND = ROUTES.length > 1 ? (multi ? "D" : "C") : (multi ? "B" : "A");
        sel = 0; selRoute = 0; alertsOpen = false; legSel = null;
        mode = host().displayMode === "fullscreen" ? "fullscreen" : "inline";
      } catch(e) {
        console.error('[ohmywind] render failed', e);
        renderBroken();
        return;
      }
      renderView();
    }

    function renderBroken(){
      teardownMap();
      ROUTES = [];
      document.documentElement.classList.remove("full");
      root.innerHTML = `<div class="failed" role="status">
        <h2>Plan de passage</h2>
        <p>Impossible d'afficher le plan ici.</p>
        <button type="button" class="btn primary" data-act="open">Ouvrir OhMyWind${ICON.ext(14)}</button>
      </div>`;
    }

    // The same picks, drawn for the mode the host shows the view in.
    function renderView(){
      teardownMap();
      document.documentElement.classList.toggle("full", isFull());
      try {
        if(isFull()) renderFull(); else renderInline();
      } catch(e) {
        console.error('[ohmywind] render failed', e);
        renderBroken();
        return;
      }
      // The map sits on top of a plan that stands without it: if it fails,
      // drop it and keep the rest, the reminder included.
      try { if(typeof L !== "undefined") buildMap(document.getElementById('ow-map'), isFull()); }
      catch(e) {
        console.error('[ohmywind] route map failed', e);
        teardownMap();
        const slot = root.querySelector('.mapslot, .fsmap');
        if(slot) slot.innerHTML = "";
      }
      fitHeight();
    }

    // ---- Host ----
    function applyContext(ctx){
      if(!ctx) return;
      if(ctx.theme) applyDocumentTheme(ctx.theme);
      if(ctx.styles && ctx.styles.variables) applyHostStyleVariables(ctx.styles.variables);
      // The phone's notch and home bar, for the fullscreen's edges.
      const sa = ctx.safeAreaInsets;
      if(sa) ["top","right","bottom","left"].forEach(k=>
        document.documentElement.style.setProperty(`--sa-${k[0]}`, `${Number(sa[k]) || 0}px`));
    }

    // While the tool runs, the waiting frame takes about the height the
    // result will, so the conversation does not jump when it lands.
    app.ontoolinput = p=>{
      const a = (p && p.arguments) || {};
      const multi = !!a.latest_departure, alt = Array.isArray(a.alternatives) && a.alternatives.length > 0;
      const h = alt ? (multi ? 660 : 560) : (multi ? 580 : 520);
      const w = root.querySelector(".wait");
      if(w) w.style.setProperty("--reserve", `${h - 32}px`);
    };
    app.ontoolresult = render;
    // A call that never completes (cancelled by the user, or a protocol
    // error the host turns into a cancellation) sends this instead.
    app.ontoolcancelled = ()=>{
      if(!SC) renderFailure("Le calcul a été interrompu avant d'aboutir. L'assistant peut le relancer.", "");
    };
    app.onhostcontextchanged = ctx=>{
      applyContext(ctx);
      if(!SC || !ROUTES.length) return;
      if(ctx.displayMode && ctx.displayMode !== mode) setMode(ctx.displayMode);
      else if(ctx.availableDisplayModes && !isFull()) renderView();
      else {
        if(ctx.containerDimensions) fitHeight();
        if((ctx.theme || ctx.styles) && mapApi) mapApi.show();
      }
    };
    try {
      await app.connect();
      applyContext(app.getHostContext());
    }
    catch (e) { console.error('[ohmywind] MCP App connect failed', e); }
  </script>
</body>
</html>
"""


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
  Mediterranean, kept only where the tide reaches 0.2 kt, and never in
  the Strait of Gibraltar, where the
  tide alone would erase the Atlantic inflow) when the waypoint falls
  inside a covered emprise; otherwise Open-Meteo Marine (SMOC, 8 km
  global, tide plus general circulation, tides from FES2014). Norway and
  Iceland answer from SMOC: atlases exist for both, but they are out of
  the French-coast scope and the Norwegian one erased the coastal current.
  Priority between atlases is explicit in their metadata (rank, then
  resolution): a validated atlas (MARC, BSH) beats a Copernicus one. An
  open-sea atlas (rank 0 basin or 1 shelf: ATLNE, MANGA, BSH 926 m,
  Copernicus) answers only where its spring tidal current reaches 0.2 kt:
  below, the general current matters more than the tide, and the global
  model, which holds it, answers. Coastal and pass atlases keep every cell.
  Each leg surfaces a ``current_source`` field so the caller knows which
  product applied (e.g. ``marc_finis_250m``, ``bsh_db_926m``,
  ``cmems_nws_1500m``, ``openmeteo_smoc``, ``unknown``).
  MARC delivers harmonic prediction (tidal + 2008-2009 mean residual)
  and excludes short-term wind-driven surge, which Open-Meteo SMOC
  captures globally. Even the MARC atlases do not replace a SHOM tide
  atlas or paper chart for fine navigation in a narrow pass.

- Current confidence (``current_confidence`` per leg): qualitative tag
  derived from the data source. ``"high"`` on SHOM Atlas C2D and on any
  atlas at 1 km or finer (MARC 250 m and 700 m, BSH 90 m and 926 m);
  ``"medium"`` on atlases coarser than 1 km (MARC ATLNE 2 km, Copernicus
  1.5 to 4.2 km) and on Open-Meteo SMOC (8 km global product); ``None``
  when no current is given.

- Unknown current (``current_source: "unknown"``, speed and direction
  ``None``): we say we do not know rather than quote a number nobody
  should trust. Two cases. A documented zone where no source describes the
  real stream (the Rance above its tidal power plant, whose basin follows
  EDF's operating orders, not the tide); and a leg passing within 3 km of a
  known pass its source cannot see (a fine atlas measured blind there, or
  any coarse source at a pass no fine source serves). The leg's ETA is
  computed without current, and a ``currents.unknown`` notice names the
  places once per passage: the sailor must use local tables or sailing
  directions there. A third case has no name: dead water in a
  coastal atlas (a river beyond the tidal model, such as the Seine above
  Tancarville, a basin, a lock), where the atlas holds a zero current; it
  is withheld the same way and raises ``currents.unknown_water`` with the
  number of legs.
  A ``currents.tidal_gap`` notice is raised when a leg whose current is
  not from a fine source crosses a zone where tidal streams are probably
  strong (a known race within 15 km, or more than 1.5 kt reconstructed
  with no fine atlas): the value is kept but probably too weak, and the
  notice names the places.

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

- Wind: Open-Meteo Forecast API (CC BY 4.0). AROME by Meteo-France.
- Sea state and global currents: Open-Meteo Marine API (Mercator SMOC).
- High-resolution French tide / current atlases: PREVIMER MARC project
  (Ifremer + SHOM cofinancement EU). Cite when republishing predictions
  derived from MARC: Pineau-Guillou Lucia (2013), "PREVIMER -
  Validation des atlas de composantes harmoniques de hauteurs et
  courants de maree", Rapport Ifremer, 89 p.
  http://archimer.ifremer.fr/doc/00157/26801/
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
    efficiency: float = DEFAULT_EFFICIENCY,
    motor_threshold_kn: float | None = None,
    motor_speed_kn: float | None = None,
) -> dict[str, Any]:
    """A sweep row, plus the deep-link only this shell can build.

    Appended after the shared fields rather than woven in: the key order is
    what the goldens record, on both shells. The link carries the engine
    settings the window was computed with, so the site recomputes this one.
    """
    window = window_view(report, score)
    window["openwind_url"] = build_ohmywind_url(
        waypoints_raw,
        window["departure"],
        report.archetype,
        motor_threshold_kn=motor_threshold_kn,
        motor_speed_kn=motor_speed_kn,
        efficiency=efficiency,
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
    motor_threshold_kn: float | None = None,
    motor_speed_kn: float | None = None,
) -> tuple[list[Any], list[dict[str, Any]], int, list[Notice]]:
    """One route's compare-windows sweep: reports, window rows, interval, notices.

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
            efficiency=efficiency,
            motor_threshold_kn=motor_threshold_kn,
            motor_speed_kn=motor_speed_kn,
        )
        for r in reports
    ]
    meta_notices: list[Notice] = []
    # The engine widens the interval when windows x segments would blow the
    # simulation budget, so report what the sweep actually did rather than
    # what was asked for.
    effective_interval = sweep_interval_hours
    if reports:
        effective_interval, _ = resolve_sweep_interval(
            (latest_dep.astimezone(UTC) - dep.astimezone(UTC)).total_seconds() / 3600,
            sweep_interval_hours,
            len(reports[0].segments),
        )
        if effective_interval != sweep_interval_hours:
            meta_notices.append(
                widened_interval_warning(
                    effective_interval, sweep_interval_hours, len(reports[0].segments)
                )
            )
    if target_eta is not None:
        windows, unmatched = filter_windows_by_target_eta(
            windows, datetime.fromisoformat(target_eta), target_eta
        )
        if unmatched is not None:
            meta_notices.append(unmatched)
    if reports:
        curves = _tide_ends(
            adapter,
            route_pts,
            min(r.departure_time for r in reports),
            max(r.arrival_time for r in reports),
        )
        if curves != (None, None):
            for w in windows:
                w.update(
                    _tide_fields(
                        adapter,
                        curves,
                        datetime.fromisoformat(w["departure"]),
                        datetime.fromisoformat(w["arrival"]),
                        dep.tzinfo,
                    )
                )
    return reports, windows, effective_interval, meta_notices


def _land_refusal(routes: list[tuple[str | None, list[Point]]], mask: LandMask) -> str | None:
    """Why a route has to be redrawn before anything is computed, or None.

    Checked before the first forecast request: a leg across the Cotentin
    used to come back as a quiet 11 h 40 passage, scored on wind over
    fields, and the user found the error on the map. Waypoints count from 1,
    as the model reads its own list; a route is named only when there are
    several.
    """
    found: list[str] = []
    for label, pts in routes:
        prefix = f'route "{label}": ' if label else ""
        found += [
            f"{prefix}waypoint {i + 1} ({pts[i].lat:.3f}, {pts[i].lon:.3f}) is inland"
            for i in waypoints_ashore(pts, mask)
        ]
        found += [
            f"{prefix}leg {c.leg + 1} (waypoint {c.leg + 1} to {c.leg + 2}) runs about "
            f"{c.land_nm:g} nm over land from {c.lat:.3f}, {c.lon:.3f}"
            for c in land_crossings(pts, mask)
        ]
    if not found:
        return None
    return (
        "This route crosses land, so no forecast was requested: "
        + "; ".join(found)
        + ". Redraw it at sea: keep the first and last waypoints where the user leaves "
        "and arrives (a harbour is at sea for this check) and add waypoints between "
        "them to go round the headland, peninsula or island each leg cuts, then call "
        "plan_passage again. A route over land is not one the boat can sail; never move "
        "the departure or the arrival to get past this check."
    )


def _land_gate(
    routes: list[tuple[str | None, list[Point]]],
    land: LandMask,
    repairs: Sequence[Repair | None],
    mode: str,
) -> tuple[list[list[Point]], list[list[int]], list[str]]:
    """The routes to plan, the server's waypoints in each and what it changed.

    ``repairs`` holds, route by route, what ``RepairPool.repair`` returned
    (None where no fine shoreline grid holds the route, and for every route
    in ``off`` mode). ``mode`` is ``OPENWIND_ROUTE_REPAIR``. ``off``: a route
    the coarse mask puts over land is refused (``_land_refusal``).
    ``compute``: a repaired route is planned in place of the one sent. ``suggest``: repaired the same way, but a
    route with a leg retraced is refused with the repaired waypoints, for the
    caller to send back. A route no fine grid holds is checked as in ``off``.
    Raises ValueError on a refusal.
    """
    out: list[list[Point]] = []
    added: list[list[int]] = []
    changes: list[str] = []
    refusals: list[str] = []
    coarse: list[tuple[str | None, list[Point]]] = []
    for (label, pts), rep in zip(routes, repairs, strict=True):
        prefix = f'Route "{label}": ' if label else ""
        if rep is None:
            coarse.append((label, pts))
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
    refusal = _land_refusal(coarse, land) if coarse else None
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


# A warning about the route rather than the departure: the same line on every
# window of a sweep. Said once, in ``meta_warnings``.
_ROUTE_LEVEL_NOTICES = ("passage.long_route",)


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
    out = []
    for w in windows:
        w = dict(w)
        notices = w.pop("notices", None) or []
        warnings = w.get("warnings") or []
        if len(notices) == len(warnings):
            hard, soft = [], []
            for n in notices:
                code = str(n.get("code"))
                if code in _ROUTE_LEVEL_NOTICES:
                    if n["message"] not in route_notes:
                        route_notes.append(n["message"])
                elif code.startswith("complexity."):
                    hard.append(n["message"])
                else:
                    soft.append(n["message"])
            w["warnings"] = hard + soft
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


def _material_current_and_tide(points: Any) -> dict[str, Any]:
    """The current and the tide at a point, only where they matter.

    Same rule as everywhere else in OhMyWind: a current under 0.3 kt or a
    tidal range under 0.5 m is noise, which covers most of the
    Mediterranean. The values are those the composite adapter already put on
    the sea series (an atlas where one covers the point, Open-Meteo Marine
    otherwise): no extra request.
    """
    out: dict[str, Any] = {}
    currents = [p for p in points if p.current_speed_kn is not None]
    if currents and max(p.current_speed_kn for p in currents) >= CURRENT_RELEVANCE_THRESHOLD_KN:
        out["current"] = {
            "source": next((p.current_source for p in currents if p.current_source), None),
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


def _tide_curve(
    adapter: MarineDataAdapter, lat: float, lon: float, start: datetime, end: datetime
) -> TideCurve | None:
    """The atlas tide curve at a point, framing ``start`` to ``end``, or None.

    Same cascade as ``get_tidal_stream``, no weather request. Chart datum
    where the MARC cell carries its ``z0_hydro_m`` and the height is MARC's;
    around mean sea level otherwise. None outside every atlas (most of the
    Mediterranean) and in a documented zone where no source is trusted.
    """
    if not isinstance(adapter, CompositeMarineAdapter):
        return None
    times = curve_times(start.astimezone(UTC), end.astimezone(UTC))
    points = adapter.apply_atlases(_bare_bundle(lat, lon, times), lat, lon).sea.points
    source = next((p.current_source for p in points if p.current_source), None)
    if source is None or source == UNKNOWN_CURRENT_SOURCE:
        return None
    heights: list[float | None] = [p.tide_height_m for p in points]
    from_marc = source.startswith("marc_")
    if any(h is None for h in heights):
        # SHOM C2D carries the current, not the height: MARC still has it.
        predicted = adapter.marc.predict_height_series(lat, lon, times)
        atlas = adapter.marc.covers(lat, lon)
        if predicted is None or atlas is None:
            return None
        heights = [float(v) for v in predicted[0]]
        source, from_marc = atlas.source_label, True
    cell = adapter.marc.cell_at(lat, lon) if from_marc else None
    return TideCurve.build(
        times,
        heights,
        source=source,
        z0_hydro_m=cell.z0_hydro_m if cell is not None else None,
    )


def _tide_ends(
    adapter: MarineDataAdapter,
    route: list[Point],
    first_departure: datetime,
    last_arrival: datetime,
) -> tuple[TideCurve | None, TideCurve | None]:
    """The tide curves at the route's first and last waypoints, over the whole sweep."""
    start, end = route[0], route[-1]
    return (
        _tide_curve(adapter, start.lat, start.lon, first_departure, last_arrival),
        _tide_curve(adapter, end.lat, end.lon, first_departure, last_arrival),
    )


def _tide_fields(
    adapter: MarineDataAdapter,
    curves: tuple[TideCurve | None, TideCurve | None],
    departure: datetime,
    arrival: datetime,
    tz: tzinfo | None,
) -> dict[str, Any]:
    """``departure_tide`` and ``arrival_tide`` where an atlas covers each end.

    Facts only: the height, its datum, the trend, the high and low water
    around it and the scale of the day. Whether that is water enough for a
    harbour is the harbour's soundings against the boat's draught, which
    this server does not know. An end no atlas covers gets no key.
    """
    out: dict[str, Any] = {}
    for key, curve, t in (
        ("departure_tide", curves[0], departure),
        ("arrival_tide", curves[1], arrival),
    ):
        if curve is None:
            continue
        local = t.astimezone(tz) if tz is not None else t
        coefficient = None
        if (
            curve.source.startswith(("shom_c2d", "marc_"))
            and isinstance(adapter, CompositeMarineAdapter)
            and adapter.shom is not None
            and adapter.shom.ref_ports
        ):
            coefficient = adapter.shom.tide_coefficient(t)
        reading = tide_reading(curve, local, coefficient=coefficient)
        if reading is not None:
            out[key] = reading
    return out


def _single_tide(
    adapter: MarineDataAdapter, route: list[Point], report: Any, tz: tzinfo | None
) -> dict[str, Any]:
    """The tide fields of one passage (single mode)."""
    curves = _tide_ends(adapter, route, report.departure_time, report.arrival_time)
    if curves == (None, None):
        return {}
    return _tide_fields(adapter, curves, report.departure_time, report.arrival_time, tz)


def _tidal_stream_view(
    adapter: MarineDataAdapter,
    lat: float,
    lon: float,
    times: list[datetime],
    heading_deg: float | None,
) -> dict[str, Any]:
    """The atlas prediction at a point, without a single weather request.

    Runs the cascade ``plan_passage`` applies leg by leg (unknown zones, SHOM
    up close, then the harmonic atlases) on a bare series of times, so a pass
    reads here exactly as it does in a plan. Outside every atlas the answer
    is "not covered", not the global model: that one costs a request, and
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
    if source == UNKNOWN_CURRENT_SOURCE:
        return {
            "covered": False,
            "reason": "a documented zone where no source describes the real stream",
            "openwind_url": link,
        }
    if source is None:
        return {
            "covered": False,
            "reason": "no tidal atlas covers this point (most of the Mediterranean, the open "
            "sea); get_marine_forecast reports the global model's current where it matters",
            "openwind_url": link,
        }
    speeds = [p.current_speed_kn for p in points]
    dirs = [p.current_direction_to_deg for p in points]
    heights = [p.tide_height_m for p in points]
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
    out: dict[str, Any] = {
        "lat": lat,
        "lon": lon,
        "covered": True,
        "source": source,
        "confidence": confidence_for_point(lat, lon, source),
        "heading_deg": heading_deg,
        "points": _table(columns, rows),
        # Slack: the dips where the stream nearly stops. A pass with a
        # double-humped flood also dips to 2 kt mid-tide, which is no slack:
        # keep the dips under a quarter of the day's strongest stream, or
        # under half a knot where the stream is weak all day.
        "slack": [
            {"time": t.isoformat(), "speed_kn": round(v, 2)}
            for t, v in _turning_points(times, speeds, highest=False)
            if v <= max(0.5, 0.25 * max((s for s in speeds if s is not None), default=0.0))
        ],
    }
    if any(h is not None for h in heights):
        out["high_waters"] = [
            {"time": t.isoformat(), "height_m": round(v, 2)}
            for t, v in _turning_points(times, heights, highest=True)
        ]
        out["low_waters"] = [
            {"time": t.isoformat(), "height_m": round(v, 2)}
            for t, v in _turning_points(times, heights, highest=False)
        ]
    if along is not None:
        out["favourable"] = _runs(times, along, lambda v: v >= CURRENT_RELEVANCE_THRESHOLD_KN)
        out["adverse"] = _runs(times, along, lambda v: v <= -CURRENT_RELEVANCE_THRESHOLD_KN)
    # Same blind spot as a plan: a coarse source is blind to every pass on
    # file (Messina under the 4.2 km Mediterranean atlas reads 1 kt where
    # 5 kt run), a fine one only to the passes it was measured missing.
    gap = unknown_pass_along(lat, lon, lat, lon, source, fine=source_confidence(source) == "high")
    if gap is not None:
        spring = f", published spring stream {gap.max_spring_kt:g} kt" if gap.max_spring_kt else ""
        out["warning"] = (
            f"{gap.zone}: the atlas does not resolve this pass{spring}; "
            "the real stream is stronger than these values"
        )
    if (
        source.startswith(("shom_c2d", "marc_"))
        and adapter.shom is not None
        and adapter.shom.ref_ports
    ):
        out["tide_coefficient"] = adapter.shom.tide_coefficient(times[0])
    out["openwind_url"] = link
    return out


def _legs_meta(reports: list[Any], windows: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The legs of every listed sweep window, for the widget only.

    The geometry travels once: every window sails the same polyline, cut into
    the same segments. The rows follow ``windows``, after any target-ETA
    filter, matched on the departure each window reports.
    """
    first = reports[0].segments if reports else ()
    if not first:
        return None
    by_departure = {
        r.departure_time.isoformat(): [
            [
                s.end_time.isoformat(),
                round(s.tws_kn, 1),
                round(s.twa_deg),
                None if s.hs_m is None else round(s.hs_m, 2),
                round(s.boat_speed_kn, 2),
                None if s.current_speed_kn is None else round(s.current_speed_kn, 2),
                None if s.current_direction_to_deg is None else round(s.current_direction_to_deg),
            ]
            for s in r.segments
        ]
        for r in reports
    }
    return {
        PLAN_UI_LEGS_META_KEY: {
            "geometry": [[first[0].start.lat, first[0].start.lon]]
            + [[s.end.lat, s.end.lon] for s in first],
            "fields": list(_LEG_FIELDS),
            "windows": [by_departure[w["departure"]] for w in windows],
        }
    }


def _tool_result(
    structured: dict[str, Any],
    meta: dict[str, Any] | None = None,
    *,
    tz: tzinfo | None = None,
) -> CallToolResult:
    """The result FastMCP would build from ``structured``, compact, plus a ``_meta``.

    Every instant goes out in ``tz``, the offset the caller sent (see
    ``_in_zone``). The text block is the JSON without FastMCP's two-space
    indent, a third of the characters the model reads; the ``_meta`` goes to
    the widget.
    """
    structured = _in_zone(structured, tz)
    meta = _in_zone(meta, tz) if meta else meta
    return CallToolResult(
        content=[TextContent(type="text", text=json.dumps(structured, ensure_ascii=False))],
        structuredContent=structured,
        _meta=meta,
    )


def build_server(
    *,
    adapter: MarineDataAdapter | None = None,
    land_mask: LandMask | None = None,
    tool_timeout_s: float | None = None,
    repair_pool: RepairPool | None = None,
) -> FastMCP:
    """Build a FastMCP server with all OhMyWind tools registered.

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
        repair_pool: the worker that repairs a route crossing land, used
            unless ``OPENWIND_ROUTE_REPAIR=off``. Defaults to a pool of its
            own on ``OPENWIND_ROUTE_GRIDS_DIR``, else the grids bundled with
            ``openwind_data``. A deployment that serves both shells passes
            the API's, so the web app and the connector repair a route with
            one code path, one set of grids and one worker.
    """
    # ``stateless_http=True`` disables the in-memory session table that
    # otherwise tracks an ``mcp-session-id`` per client across requests.
    # All OhMyWind tools are idempotent point-in-time fetches with no
    # cross-call state, so stateless is strictly correct AND removes a
    # whole class of intermittent failures: any restart of the HF Space
    # process (cold-start after sleep, sync redeploy, OOM) wipes the
    # session table, and clients still holding an old session-id from a
    # prior process life get a JSON-RPC ``-32600 "Session not found"``.
    # With the flag on this can't happen.
    #
    # ``json_response=True`` switches the streamable-http response type
    # from SSE chunks to a single JSON envelope. We don't emit progress
    # notifications, so SSE buys nothing here. JSON also plays nicer
    # with intermediaries (HF's edge proxy, browser fetch, Postman).
    #
    # Per the official MCP Python SDK README, this combo is the
    # recommended config for production deployments.
    server: FastMCP = FastMCP(
        SERVER_NAME,
        instructions=SERVER_INSTRUCTIONS,
        stateless_http=True,
        json_response=True,
    )
    # FastMCP takes no ``version`` below mcp 1.28 (the pin window); the
    # low-level server it wraps does, and fills serverInfo from it.
    server._mcp_server.version = SERVER_VERSION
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
    timeout_s = tool_timeout_s if tool_timeout_s is not None else tool_timeout_from_env()
    # Route repair: off by default; ``compute`` or ``suggest`` from
    # OPENWIND_ROUTE_REPAIR, on the shoreline grids bundled with
    # openwind_data unless OPENWIND_ROUTE_GRIDS_DIR names others. Off, no
    # pool is built (a pool handed in is ignored) and no grid is read. The
    # repair is a second of search: it runs in a worker process, never on
    # the event loop the other requests share.
    repair_mode = parse_repair_mode(os.environ.get("OPENWIND_ROUTE_REPAIR"))
    if repair_mode == "off":
        repair_pool = None
    elif repair_pool is None:
        repair_pool = RepairPool(os.environ.get("OPENWIND_ROUTE_GRIDS_DIR"))
    methodology = _METHODOLOGY.replace(
        "{land_rule}",
        _METHODOLOGY_LAND_COARSE if repair_pool is None else _METHODOLOGY_LAND_REPAIR,
    )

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
                    # see comment on `_PLAN_WIDGET_HTML`.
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
        JSON-RPC dialect on the postMessage channel) and renders, in one
        skeleton, the choice of departure or route, the summary of the one
        chosen, its alerts and a map of the route from ``waypoints``. The map
        is optional: without Leaflet or tiles, the rest still renders.
        """
        # Substituted at serve time: the widget's fallback CTA has to name the
        # same environment the deep-links point at, or a plan rendered on dev
        # would hand the tester a link to production. The tile URL comes from
        # the constant the CSP is derived from, so the two cannot drift.
        return (
            _PLAN_WIDGET_HTML.replace("__WEB_BASE__", WEB_BASE)
            .replace("__WEB_HOST__", WEB_HOST)
            .replace("__TILE_URL__", OSM_TILE_URL)
            .replace("__LEGS_META_KEY__", PLAN_UI_LEGS_META_KEY)
            .replace("__ALT_LEGS_META_KEY__", PLAN_UI_ALT_LEGS_META_KEY)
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
    @functools.partial(guarded, timeout_s=timeout_s)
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
            end: ISO-8601 datetime, timezone-aware.
            models: optional list of model names. Leave it unset for the
                automatic choice: AROME (1.3 km) wherever it reaches the
                window, and the next model that reaches its end when the
                window runs past two days. Name several models (``["arome",
                "icon_eu", "ecmwf", "gfs"]``) only when the user asks whether
                the models agree: each one costs a request.

        Returns hourly ``wind`` per model (speed, direction it comes from,
        gusts, in knots), ``sea`` (wave height, period, direction), and, only
        where they are material, ``current`` (speed in knots, direction it
        flows to, from a tidal atlas where one covers the point) and ``tide``
        (height around mean sea level: read the range and the times of high
        and low water from it, not a depth over chart datum). Each series is
        a table: ``columns`` names the fields once, each of ``rows`` is one
        hour. Also ``openwind_url``, the OhMyWind map centred on the point.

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
        start_dt = datetime.fromisoformat(start)
        end_dt = datetime.fromisoformat(end)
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
            | _material_current_and_tide(bundle.sea.points)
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
    @functools.partial(guarded, timeout_s=timeout_s)
    async def get_tidal_stream(
        lat: float,
        lon: float,
        start: str,
        end: str,
        heading_deg: float | None = None,
        step_minutes: int = 30,
    ) -> Annotated[CallToolResult, dict[str, Any]]:
        """The tidal stream and the tide at one point, from the tidal atlases alone.

        For the questions about a pass or a harbour entrance: when to be at
        the Raz de Sein to carry the stream, when the Fromveur turns, how
        hard it runs at Port-Navalo tomorrow, when high water is at Chausey.
        Costs no weather request: harmonic predictions from the atlases this
        server ships (SHOM, MARC and others), the same ones ``plan_passage``
        applies leg by leg.

        Args:
            lat: latitude in degrees, at sea, in the pass itself.
            lon: longitude in degrees.
            start: ISO-8601 datetime with the user's UTC offset; every time
                in the answer comes back in that offset.
            end: ISO-8601 datetime, timezone-aware. At most 400 steps.
            heading_deg: optional course through the point (true degrees,
                the direction you head to). With it, each step gets
                ``along_kn`` (positive: the stream carries you, negative: it
                stems you) and the answer lists the ``favourable`` and
                ``adverse`` windows.
            step_minutes: 5 to 180, default 30.

        Returns ``covered``, ``source``, ``confidence``, ``points`` (a table:
        ``columns`` time, ``speed_kn``, ``direction_to_deg`` it flows to,
        ``along_kn``, ``height_m`` around mean sea level; one row per step),
        ``slack`` (the moments the stream nearly
        stops), ``high_waters`` / ``low_waters``, ``favourable`` /
        ``adverse`` when a heading is given, ``tide_coefficient`` (French
        national coefficient, Brest, on French atlases), a ``warning`` when
        the atlas does not resolve the pass, and ``openwind_url``.

        Outside every atlas (most of the Mediterranean, the open sea)
        ``covered`` is false; ``get_marine_forecast`` returns the global
        model's current there, where it matters.

        Astronomical tide only: no surge, no wind-driven current. The windows
        are facts about the stream, not a recommendation: weigh them against
        the wind (``get_marine_forecast``) and the whole passage
        (``plan_passage``). No widget comes with this tool.
        """
        validate_point(lat, lon)
        start_dt = datetime.fromisoformat(start)
        end_dt = datetime.fromisoformat(end)
        if start_dt.tzinfo is None or end_dt.tzinfo is None:
            raise ValueError("start and end must be timezone-aware")
        if end_dt <= start_dt:
            raise ValueError("end must be after start")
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
    ) -> Annotated[CallToolResult, dict[str, Any]]:
        """Plan an A→B passage. Compare departure windows by default; pin a
        single departure only when the user gives an explicit time.

        ## Tool routing: read this first

        Before calling, classify the user's question:

        1. **Pure weather lookup at a point** ("y aura-t-il du vent à Cassis
           samedi à 14h ?", "quelles vagues dimanche au cap Sicié ?"): call
           ``get_marine_forecast``. Do NOT call
           ``plan_passage``: there's no route to plan.

        2. **Trajet question with a flexible date** ("Marseille → Porquerolles
           ce week-end", "demain ou après-demain", "dans les prochains jours"):
           call ``plan_passage`` in **compare-windows mode**, passing
           ``latest_departure`` (e.g. earliest+48h) and ``sweep_interval_hours``
           (3 or 6 typically) so the user sees several departure scenarios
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

        Single mode:

        - ``passage``: per-segment timing report (distance_nm, duration_h,
          model used, segments[] with TWS/TWA/boat_speed/Hs and the sea
          state decided per segment, ``sea_level`` and ``sea_flag``, warnings).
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
        - ``polar_notice``: only when you passed ``polar``, intended for the
          user.
        - ``disclaimer``: usage warning intended for the user
          (decision-support tool, not a navigation instrument).

        Compare-windows mode (``latest_departure`` set):

        - ``mode``: ``"multi_window"``.
        - ``sweep``: ``earliest`` / ``latest`` / ``interval_hours`` /
          ``window_count``.
        - ``windows[]``: each entry has ``departure``, its ``weekday``,
          ``arrival``, ``duration_h``, ``distance_nm``, ``complexity`` (level
          + label + rationale), ``conditions_summary`` (tws_min/max,
          predominant sail angle, hs_min/max), ``warnings`` (the difficulty
          first), ``openwind_url``, and ``departure_tide`` /
          ``arrival_tide`` where an atlas covers that end.
        - ``meta_warnings``: notes about the whole sweep or the route ("3
          fenêtres ignorées …", a long route sampled more sparsely).
        - ``waypoints``: the route planned, once for all windows (see single
          mode), and ``route_changes`` when the server repaired it.
        - ``route_label`` and ``alternatives[]``, only when you passed
          alternatives: each alternative has its ``label``, ``waypoints``
          and its own ``windows[]``, same departures.
        - ``route_notice`` and ``polar_notice``: same as in single mode.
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
        boat gets in depends on the harbour's soundings and its draught,
        which this server does not know. Weigh them in the choice of the
        departure; on a tidal coast, sweep from early morning so departures
        that arrive with water are compared.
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
        ``_meta``. In compare-windows mode it lists the departures; the one
        the user selects (the earliest at first) drives a map of the route
        you drew, coloured by its wind, and its per-leg detail. In single
        mode it shows the figures, the map and the per-leg detail. The user
        sees your waypoints on that map, one more reason to keep every leg at
        sea.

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
                canal the coarse shoreline counts as land (the Seine to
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
        # Same guards, same wording as the REST layer. FastMCP turns any
        # exception raised in a tool into an isError result carrying str(exc),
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

        dep = datetime.fromisoformat(departure)
        model = _resolve_model(model)
        alts = _parse_alternatives(alternatives)
        main_label = (route_label or "Variante A").strip()[:40]
        main_added: list[int] = []
        alts_added: list[list[int]] = [[] for _ in alts]
        route_changes: list[str] = []
        if not inland_waterway:
            routes: list[tuple[str | None, list[Point]]] = [(main_label if alts else None, pts)]
            routes += [(label, p) for label, p in alts]
            repairs = [await repair_pool.repair(p) if repair_pool else None for _, p in routes]
            fixed, added, route_changes = _land_gate(routes, land, repairs, repair_mode)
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

        # --- SWEEP MODE ---
        if latest_departure is not None:
            latest_dep = datetime.fromisoformat(latest_departure)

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
                    motor_threshold_kn=motor_threshold_kn,
                    motor_speed_kn=motor_speed_kn,
                )

            reports, windows, effective_interval, meta_notices = await sweep_route(
                pts, _route_view(pts, main_added)
            )
            body = sweep_view(
                earliest=dep,
                latest=latest_dep,
                interval_hours=effective_interval,
                windows=windows,
                meta_notices=meta_notices,
            ) | {"waypoints": _route_view(pts, main_added)}
            route_notes: list[str] = []
            body["windows"] = _model_windows(body["windows"], route_notes, dep.tzinfo)
            meta = _legs_meta(reports, windows)
            if alts:
                alt_entries, alt_legs = [], []
                for (label, alt_pts), alt_added in zip(alts, alts_added, strict=True):
                    alt_reports, alt_windows, _, _ = await sweep_route(
                        alt_pts, _route_view(alt_pts, alt_added)
                    )
                    alt_entries.append(
                        {
                            "label": label,
                            "waypoints": _route_view(alt_pts, alt_added),
                            "windows": _model_windows(alt_windows, route_notes, dep.tzinfo),
                        }
                    )
                    alt_legs.append(
                        (_legs_meta(alt_reports, alt_windows) or {}).get(PLAN_UI_LEGS_META_KEY)
                    )
                body |= {"route_label": main_label, "alternatives": alt_entries}
                meta = (meta or {}) | {PLAN_UI_ALT_LEGS_META_KEY: alt_legs}
            body["meta_warnings"] = route_notes + list(body.get("meta_warnings") or [])
            return _tool_result(
                _drop_notices(body | closing),
                meta,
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

        # The settings this plan was computed with, carried by every link so
        # the site recomputes the same plan (issue #534).
        link_settings: dict[str, Any] = {
            "motor_threshold_kn": motor_threshold_kn,
            "motor_speed_kn": motor_speed_kn,
            "efficiency": efficiency,
        }
        body = (
            passage_envelope(report, score)
            | _single_tide(fetch_adapter, pts, report, dep.tzinfo)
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
                alt_entries.append(
                    {"label": label, "waypoints": _route_view(alt_pts, alt_added)}
                    | passage_envelope(alt_report, _score_complexity(alt_report, max_hs_m=max_hs_m))
                    | _single_tide(fetch_adapter, alt_pts, alt_report, dep.tzinfo)
                    | {
                        "openwind_url": build_ohmywind_url(
                            alt_raw, departure, archetype, **link_settings
                        )
                    }
                )
            body |= {"route_label": main_label, "alternatives": alt_entries}
        return _tool_result(
            _drop_notices(body | closing),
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
            _land_rule(
                _PLAN_LAND_COARSE if repair_pool is None else _PLAN_LAND_REPAIR, land_indent
            ),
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
    )(guarded(plan_passage, timeout_s=timeout_s))
    _inline_schema_refs(server, "plan_passage")

    return server


def _inline_schema_refs(server: FastMCP, tool_name: str) -> None:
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
