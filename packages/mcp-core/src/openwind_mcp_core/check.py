# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""What ``check_passage`` answers: what to look up and ask before computing.

The tide at both ends, the daylight and a rough duration, without a weather
request. From those the server suggests two things and no more: look up the
access rule of a harbour the tide can close, and ask the user what only they
know (draught, night), when the answer can change the departure. The
assistant decides.

No depth here: the open bathymetry (EMODnet, a 115 m grid) was measured against
harbours on 2026-12-22 and is wrong by metres inside them, sometimes the wrong
way. On a tidal coast most harbours are therefore worth a look, on purpose.

Pure: the caller predicts the curves and the sun.
"""

from __future__ import annotations

import itertools
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Literal

from openwind_data.currents.tide_facts import TideCurve
from openwind_data.routing.archetypes import BoatPolar, lookup_polar

from .facts import TIDAL_RANGE_M

# Seas where a missing height is not worth a question, as (south, north, west,
# east) boxes: their tide stays under about a metre. A height can be missing on
# a coast with a big tide too (the German Bight, the west of Scotland, the head
# of an estuary), and there it is a reason to look the harbour up.
_LITTLE_TIDE = (
    (30.0, 41.2, -5.6, 36.5),  # Mediterranean, south of Barcelona
    (41.2, 44.6, 2.5, 20.0),  # Gulf of Lion, Ligurian Sea, middle Adriatic
    (44.6, 46.0, 12.0, 15.0),  # head of the Adriatic
    (40.8, 47.0, 26.0, 42.0),  # Marmara and the Black Sea
    (53.8, 60.0, 9.9, 30.5),  # Baltic, Danish straits, Kattegat
    (60.0, 66.0, 17.0, 30.5),  # Gulf of Bothnia
)
# The Gulf of Gabès, near 2 m at springs, is in the first box.
_BIG_TIDE_WITHIN = ((33.2, 35.3, 9.8, 12.0),)
MAX_DAYS = 3

# For the user, beside every water height the tools give. The atlases describe
# open water: past a breakwater or up a creek nothing in them says they are off.
TIDE_NOTICE = (
    "Water heights are computed, not published: they can be wrong inside a harbour. "
    "Check the tide table of the port before relying on one."
)

# A straight line through an island gave half an hour for a trip of four, and an
# assistant told it to the user as the answer. The duration is then the one of a
# way round, or none.
WAY_ROUND_NOTICE = (
    "The straight line between these points crosses land: this duration is for the shortest way "
    "round it. Draw the real route for plan_passage, which gives the duration to tell the user."
)
OVER_LAND_NOTICE = (
    "No duration: the straight line between these points crosses land, so the trip is longer than "
    "it looks, sometimes several times longer. Only plan_passage gives its duration, with "
    "waypoints that go round the land. Give the user no duration and no advice on the way to go "
    "before it has answered."
)

_LAND_NOTICES = {"round": WAY_ROUND_NOTICE, "unknown": OVER_LAND_NOTICE}

_CRUISE_TWS_KN = 12.0
_CRUISE_TWA_DEG = (60.0, 90.0, 120.0, 150.0)
# No boat named yet: a 30 ft cruiser's figure.
DEFAULT_CRUISE_KN = 4.5


def little_tide(lat: float, lon: float) -> bool:
    """Whether the point is in a sea whose tide never closes a harbour."""

    def inside(boxes: tuple[tuple[float, float, float, float], ...]) -> bool:
        return any(s <= lat <= n and w <= lon <= e for s, n, w, e in boxes)

    return inside(_LITTLE_TIDE) and not inside(_BIG_TIDE_WITHIN)


@dataclass(frozen=True, slots=True)
class End:
    """One end of the route: its tide, or why it is unknown.

    ``little_tide``: no height is known there, and none is missed.
    """

    curve: TideCurve | None
    unknown_reason: str | None = None
    little_tide: bool = False


def cruise_speed_kn(polar: BoatPolar | None, efficiency: float) -> float:
    """The boat's average reaching speed in a moderate breeze, no forecast read."""
    if polar is None:
        return DEFAULT_CRUISE_KN
    speeds = [lookup_polar(polar, _CRUISE_TWS_KN, twa) for twa in _CRUISE_TWA_DEG]
    return max(1.0, efficiency * sum(speeds) / len(speeds))


def _days(start: datetime, end: datetime) -> tuple[datetime, datetime]:
    """The local calendar days from ``start`` to ``end``, ``MAX_DAYS`` at most."""
    first = start.replace(hour=0, minute=0, second=0, microsecond=0)
    last = end.astimezone(start.tzinfo).replace(hour=0, minute=0, second=0, microsecond=0)
    return first, min(last, first + timedelta(days=MAX_DAYS - 1)) + timedelta(days=1)


def end_view(end: End, start: datetime, until: datetime) -> dict[str, Any]:
    """High and low waters of the days concerned, and their range."""
    out: dict[str, Any] = {}
    if end.curve is None:
        out["tide"] = {"status": "unknown", "reason": end.unknown_reason or "no_atlas"}
    else:
        first, last = _days(start, until)
        fmt = "%H:%M" if last - first <= timedelta(days=1) else "%Y-%m-%d %H:%M"
        extremes = [
            (e.time.astimezone(start.tzinfo), e.height_m, e.kind) for e in end.curve.extremes
        ]
        around = [e for e in extremes if first <= e[0] < last]
        for key, kind in (("high_waters", "high"), ("low_waters", "low")):
            out[key] = [[t.strftime(fmt), round(h, 1)] for t, h, k in around if k == kind]
        out["datum"] = end.curve.datum
        out["day_max_range_m"] = round(_range(extremes, first, last), 1)
    return out


def _range(
    extremes: Sequence[tuple[datetime, float, str]], first: datetime, last: datetime
) -> float:
    ranges = [
        abs(a[1] - b[1])
        for a, b in itertools.pairwise(extremes)
        if first <= a[0] < last or first <= b[0] < last
    ]
    return max(ranges, default=0.0)


def _tide_can_close(end: End, view: dict[str, Any]) -> bool:
    if end.curve is None:
        return not end.little_tide
    return view["day_max_range_m"] >= TIDAL_RANGE_M


def check_view(
    departure_end: End,
    arrival_end: End,
    *,
    departure: datetime,
    latest_departure: datetime | None,
    estimate_h: float,
    sunrise: datetime | None,
    sunset: datetime | None,
    asked_at_night: bool,
    draught_m: float | None,
    night_ok: bool | None,
    access_known: tuple[bool, bool] = (False, False),
    land: Literal["round", "unknown"] | None = None,
) -> dict[str, Any]:
    """The answer, its suggestions and the next step.

    ``asked_at_night``: the hour the user named leaves or lands in the dark.
    ``access_known``: the rule of that end was given already.
    ``land``: the points sent run over land. ``round``: ``estimate_h`` is for a
    way round it. ``unknown``: no such way was found, ``estimate_h`` is too
    short to be said and only picks the days of the tide.
    """
    latest = latest_departure or departure
    crossing = timedelta(hours=estimate_h)
    views = (
        end_view(departure_end, departure, latest),
        end_view(arrival_end, departure + crossing, latest + crossing),
    )
    closable = [
        _tide_can_close(end, view)
        for end, view in zip((departure_end, arrival_end), views, strict=True)
    ]
    look_up = [
        name
        for name, closes, known in zip(
            ("departure", "arrival"), closable, access_known, strict=True
        )
        if closes and not known
    ]
    daylight = {}
    long_for_the_day = False
    if sunrise is not None and sunset is not None:
        daylight = {"daylight": {"sunrise": f"{sunrise:%H:%M}", "sunset": f"{sunset:%H:%M}"}}
        long_for_the_day = crossing > (sunset - sunrise) / 2
    ask = []
    if draught_m is None and any(closable):
        ask.append("draught_m")
    if night_ok is None and (long_for_the_day or asked_at_night):
        ask.append("night_ok")
    return {
        **daylight,
        **({"estimate_h": round(estimate_h * 2) / 2} if land != "unknown" else {}),
        **({"estimate_notice": _LAND_NOTICES[land]} if land else {}),
        "departure_end": views[0],
        "arrival_end": views[1],
        "suggest": {"look_up_access": look_up, "ask": ask},
        **(
            {"tide_notice": TIDE_NOTICE}
            if any(e.curve for e in (departure_end, arrival_end))
            else {}
        ),
        "next_step": _next_step(
            look_up,
            ask,
            daylight,
            None if land == "unknown" else estimate_h,
            tide_closes=any(closable),
        ),
    }


def _next_step(
    look_up: list[str],
    ask: list[str],
    daylight: dict[str, Any],
    estimate_h: float | None,
    *,
    tide_closes: bool,
) -> str:
    steps = []
    if look_up:
        which = "both harbours" if len(look_up) == 2 else f"the {look_up[0]} harbour"
        steps.append(
            f"Search the web for the access rule (sill, gate, lock, bar) of {which}, and for a bar "
            "the swell and the tide that close it. Never invent one: keep its source, and if you "
            "find none, tell the user to ask the harbour office."
        )
    if ask:
        questions = {
            "draught_m": "the boat's draught (the part of the boat below the water, keel included)",
            "night_ok": "whether sailing at night is fine"
            + (
                " (daylight {sunrise} to {sunset}".format(**daylight["daylight"])
                + (f", about {max(1, round(estimate_h))} h under way)" if estimate_h else ")")
                if daylight
                else ""
            ),
        }
        steps.append(
            f"Ask the user in one message, with the reason: {' and '.join(questions[a] for a in ask)}. "
            "'I don't know' is an answer: compute anyway."
        )
    if not steps:
        now = "Nothing to look up or ask: call plan_passage now"
        return now + ("." if estimate_h is not None else ", with waypoints that go round the land.")
    steps.append(
        "Then call plan_passage with what you learnt (draught_m, night_ok, departure_access, "
        "arrival_access)"
        + ("." if estimate_h is not None else ", and with waypoints that go round the land.")
    )
    if tide_closes:
        steps.append(
            "When the user has not set the hour, a range over the whole day costs the same as two "
            "hours; a short one hides the departures the tide opens later."
        )
    return " ".join(steps)
