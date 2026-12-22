# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""Deep-link helper used by ``plan_passage``.

Historically this module also generated a ~5 KB self-contained HTML widget
that the LLM was asked to inject verbatim into chat. That pattern was fragile
across hosts (Cursor / Le Chat / terminal would code-fence or sanitize it),
so we removed it in PR #74 and migrated to MCP Apps: a sandboxed
``ui://openwind/plan-passage`` resource that iframes ohmywind.fr/plan
directly. The web app is now the single source of visual truth.

(The resource URI still carries the pre-rebrand ``openwind`` segment. It is a
contract identifier resolved by hosts, not display copy, so it is renamed in a
later phase alongside the Space and module renames.)

Only the URL builder remains here — used both by the tool's response payload
and by the MCP Apps resource template.
"""

from __future__ import annotations

import logging
import math
import os
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote, urlsplit

from openwind_data.routing import validate_motor

_logger = logging.getLogger(__name__)

DEFAULT_WEB_BASE = "https://ohmywind.fr"

# Which web app the deep-links point at, per environment.
#
# This was hard-coded to production, so the dev Space handed out production
# links: every plan produced while testing sent the tester to the live site,
# and nothing exercised the dev front end. The web app has had `VITE_API_BASE`
# per environment from the start; this is the missing mirror of it.
#
# Set `OHMYWIND_WEB_BASE=https://dev.ohmywind.fr` on the dev Space. Unset, it
# stays on production, so an unconfigured deployment behaves as before rather
# than emitting links to nowhere.
WEB_BASE_ENV_VAR = "OHMYWIND_WEB_BASE"


def _resolve_web_base() -> str:
    """Read and sanity-check the configured web base, else fall back.

    A malformed value would be baked into every deep-link we hand out, so a bad
    setting degrades to production rather than shipping broken URLs quietly.
    """
    raw = (os.environ.get(WEB_BASE_ENV_VAR) or "").strip().rstrip("/")
    if not raw:
        return DEFAULT_WEB_BASE
    parts = urlsplit(raw)
    if parts.scheme not in ("http", "https") or not parts.netloc:
        _logger.warning(
            "ohmywind: ignoring %s=%r (need an absolute http(s) URL), using %s",
            WEB_BASE_ENV_VAR,
            raw,
            DEFAULT_WEB_BASE,
        )
        return DEFAULT_WEB_BASE
    return raw


WEB_BASE = _resolve_web_base()


# ``plan_passage``'s ``efficiency`` default, the tool signature reads it from
# here. The deep-link carries ``eff`` only when the call departs from it, so a
# plan at the default keeps the URL it always had.
DEFAULT_EFFICIENCY = 0.75


def _short(x: float) -> str:
    """A number as the web parser reads it: ``4``, ``5.5``, ``0.85``."""
    return f"{x:g}"


def _polyline(waypoints: list[dict[str, Any]]) -> str:
    """``lat,lon;lat,lon``: three decimals, five for a route the server repaired.

    Three decimals (about 100 m) for a route as the model drew it, the links'
    historical form. A route the server repaired (a waypoint carries
    ``by_server``) hugs the coast it was retraced round: rounded to 100 m a
    point could fall ashore and the web app would repair it again,
    differently. Five decimals, as the web app writes its own links, keep the
    route the connector planned.
    """
    decimals = 5 if any(w.get("by_server") for w in waypoints) else 3
    return ";".join(f"{w['lat']:.{decimals}f},{w['lon']:.{decimals}f}" for w in waypoints)


@dataclass(frozen=True)
class Slots:
    """Several departures of one route: opens the site's comparison of hours.

    ``first`` and ``last`` are the first and last departures computed, whether
    or not the answer lists them all, ``step_h`` the hours between two.
    """

    first: str
    last: str
    step_h: int

    def query(self) -> str:
        return (
            f"&compare=slots&from={quote(self.first, safe='')}"
            f"&to={quote(self.last, safe='')}&step={self.step_h}"
        )


@dataclass(frozen=True)
class Tracks:
    """Several routes at one departure: opens the site's comparison of routes.

    ``chosen`` names the route the link opens on (its ``wpts``), ``others``
    are the ones it is compared with, each with its name.
    """

    chosen: str
    others: Sequence[tuple[str, list[dict[str, Any]]]]

    def query(self) -> str:
        alts = "".join(f"&alt={_polyline(points)}" for _, points in self.others)
        # "|" separates the names, so none may hold one.
        names = "|".join(
            name.replace("|", "/") for name in (self.chosen, *(name for name, _ in self.others))
        )
        return f"&compare=tracks{alts}&names={quote(names, safe='')}"


def build_ohmywind_url(
    waypoints: list[dict[str, Any]],
    departure_iso: str,
    archetype: str,
    *,
    motor_threshold_kn: float | None = None,
    motor_speed_kn: float | None = None,
    efficiency: float = DEFAULT_EFFICIENCY,
    draught_m: float | None = None,
    night: bool | None = None,
    compare: Slots | Tracks | None = None,
) -> str:
    """Build the ``/plan`` deep-link URL for the configured web app.

    Used as the always-on fallback CTA for clients that don't render the MCP
    Apps iframe (Le Chat, Goose, terminals) — they show this URL as the
    link to adjust the route or the departure on the site.

    The plan's engine settings ride along so the site recomputes the plan the
    conversation gave, not one under the visitor's saved boat (issue #534):

    - ``motor=<threshold>,<speed>`` in knots, only when both are set and
      valid. Either alone is ignored by the engine (``validate_motor`` and
      :class:`BoatPolar`), so the link ignores it too.
    - ``eff=<efficiency>``, only when it differs from :data:`DEFAULT_EFFICIENCY`.

    - ``draught=<metres>`` and ``night=0`` or ``1``, only when known. The rule
      of a harbour is never in the link.

    They come after the historical parameters, whose order does not change.
    ``compare`` comes last: ``wpts`` and ``departure`` name what is chosen in
    any case, so an app that does not read it opens the right plan. The plan
    card composes the same links for what the user picks (``planLink`` in
    ``plan_card.html``): change both together.

    Deep-links emitted before the rebrand pointed at ``openwind.fr``; those
    keep working through the 301 that fronts the old domain.
    """
    dep = quote(departure_iso, safe="")
    url = f"{WEB_BASE}/plan?wpts={_polyline(waypoints)}&departure={dep}&archetype={archetype}"
    if motor_threshold_kn is not None and motor_speed_kn is not None:
        try:
            validate_motor(motor_threshold_kn, motor_speed_kn)
        except ValueError:
            pass
        else:
            url += f"&motor={_short(motor_threshold_kn)},{_short(motor_speed_kn)}"
    if (
        math.isfinite(efficiency)
        and 0.0 < efficiency <= 1.0
        and _short(efficiency) != _short(DEFAULT_EFFICIENCY)
    ):
        url += f"&eff={_short(efficiency)}"
    if draught_m is not None and math.isfinite(draught_m) and draught_m > 0:
        url += f"&draught={_short(draught_m)}"
    if night is not None:
        url += f"&night={int(night)}"
    return url + compare.query() if compare else url


def build_explore_url(lat: float, lon: float, zoom: int = 11) -> str:
    """The web app's map, centred on a point.

    For the answers that have no plan to open: a forecast or a tidal stream at
    one point. The map opens there and the user picks the spot. Same
    ``center``/``zoom`` parameters the web app already reads to carry its
    camera between pages (``web/src/utils/mapViewParams.ts``).
    """
    return f"{WEB_BASE}/?center={lat:.4f},{lon:.4f}&zoom={zoom}"
