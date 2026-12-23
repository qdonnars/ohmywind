# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""From the engine's reports to the facts of a trip, for ``plan_passage``.

``facts.py`` words them, ``access.py`` compares a harbour rule; this module reads
what they need from a computed route: gusts, night, the tide at both ends.
"""

from __future__ import annotations

import itertools
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta, tzinfo
from typing import Any

from openwind_data.currents.tide_facts import TideCurve
from openwind_data.routing.geometry import Point, haversine_distance
from openwind_data.sun import NIGHT_MARGIN, night_arrival, night_departure, sun_times

from .access import AccessRule, read_access
from .facts import (
    TIDAL_RANGE_M,
    Departure,
    Stream,
    TripFacts,
    card_view,
    labels_of,
    metres,
    stream_side,
    trip_facts,
)

# An alternative that leaves from or lands at the same harbour as the main
# route keeps its access rule. Another destination has another harbour.
SAME_HARBOUR_NM = 0.5

# The engine's warnings a fact already says, by code: the card would
# show the line twice.
_SAID_BY_A_FACT = (
    "complexity.wind.4",
    "complexity.wind.5",
    "complexity.current",
    "currents.overpowered",
    "currents.underestimated",
    "currents.unknown",
    "strong_gust",
)
_AGAINST = "complexity.current"
_OVERPOWERED = "currents.overpowered"
_TOO_LOW = "currents.underestimated"
_UNKNOWN = "currents.unknown"

HOW_TO_READ = (
    "facts: what is true of each departure, in the order of the trip, not a ranking. Water "
    "missing or access closed at the departure means the boat cannot leave at that hour under "
    "the rule given. The card shows every departure in windows."
)


@dataclass(frozen=True, slots=True)
class TripLimits:
    """What the user said of the boat, the night and the harbours."""

    draught_m: float | None = None
    night_ok: bool | None = None
    departure_access: AccessRule | None = None
    arrival_access: AccessRule | None = None

    @property
    def nothing_said(self) -> bool:
        """No answer to any of ``check_passage``'s questions: it was likely skipped."""
        return (
            self.draught_m is None
            and self.night_ok is None
            and self.departure_access is None
            and self.arrival_access is None
        )

    def for_route(self, route: Sequence[Point], main: Sequence[Point]) -> TripLimits:
        """The same limits on an alternative, its harbour rules kept where it shares the end."""

        def shared(end: int) -> bool:
            return haversine_distance(route[end], main[end]) <= SAME_HARBOUR_NM

        return TripLimits(
            self.draught_m,
            self.night_ok,
            self.departure_access if shared(0) else None,
            self.arrival_access if shared(-1) else None,
        )


@dataclass(frozen=True, slots=True)
class RouteFacts:
    payload: dict[str, Any]
    card: dict[str, Any]


def day_range_m(curve: TideCurve | None) -> float:
    """The largest rise or fall on the curve, 0 without one."""
    if curve is None:
        return 0.0
    heights = [e.height_m for e in curve.extremes]
    return max((abs(a - b) for a, b in itertools.pairwise(heights)), default=0.0)


def tide_matters(curves: tuple[TideCurve | None, TideCurve | None]) -> list[str]:
    """The ends where the tide can close a harbour."""
    return [
        end
        for end, curve in zip(("departure", "arrival"), curves, strict=True)
        if day_range_m(curve) >= TIDAL_RANGE_M
    ]


def _instant(t: datetime, tz: tzinfo | None) -> str:
    """An instant exactly as ``server._in_zone`` sends it: the key the card matches on."""
    return (t.astimezone(tz) if tz is not None else t).isoformat(timespec="minutes")


def _strongest_stream(report: Any, tz: tzinfo | None) -> Stream | None:
    """The strongest current of the trip, ``None`` where none is known."""
    met = []
    for s in report.segments:
        # The strongest along the leg where an atlas follows it, else its middle.
        speed, sets_to = s.current_max_kn, s.current_max_direction_to_deg
        if speed is None:
            speed, sets_to = s.current_speed_kn, s.current_direction_to_deg
        if speed is not None and sets_to is not None:
            met.append((speed, sets_to, s))
    if not met:
        return None
    speed, sets_to, leg = max(met, key=lambda m: m[0])
    return Stream(
        speed_kn=speed,
        sets_to_deg=sets_to,
        bearing_deg=leg.bearing_deg,
        start=leg.start_time.astimezone(tz),
        end=leg.end_time.astimezone(tz),
    )


def _chop(report: Any, engine_says: str | None) -> str | None:
    """Where the wind meets the current, with the side of the boat it runs on.

    The engine's sentence is written from the wind ("vent contre courant").
    Beside the strongest stream, written from the boat, an assistant kept
    "contre" and announced a foul stream where it was fair: one point of view.
    """
    if engine_says is None:
        return None
    speeds, sides, miles = [], {}, 0.0
    for s in report.segments:
        if s.sea_flag != "wind_against_current":
            continue
        speed, sets_to = s.current_max_kn, s.current_max_direction_to_deg
        if speed is None or sets_to is None:
            speed, sets_to = s.current_speed_kn, s.current_direction_to_deg
        if speed is None or sets_to is None:
            continue
        speeds.append(speed)
        sides[stream_side(sets_to, s.bearing_deg)] = None
        miles += s.distance_nm
    if not speeds:
        return engine_says
    return (
        f"Mer hachée probable sur {max(miles, 1):.0f} nm, là où le vent rencontre le courant "
        f"(courant {' puis '.join(sides)}, jusqu'à {metres(max(speeds))} kn)"
    )


def _nights_at_sea(
    start: Point, end: Point, leaves: datetime, lands: datetime
) -> tuple[tuple[datetime, datetime], ...]:
    """The nights the trip holds from sunset to sunrise, the margin of ``sun`` allowed.

    Sunset where the boat leaves, sunrise where it lands: over a night at sea
    the two differ by minutes.
    """
    nights = []
    day = leaves.date() - timedelta(days=1)
    while day < lands.date():
        dusk = sun_times(start.lat, start.lon, day, leaves.tzinfo)
        dawn = sun_times(end.lat, end.lon, day + timedelta(days=1), leaves.tzinfo)
        day += timedelta(days=1)
        if dusk is None or dawn is None:
            continue
        dark, light = dusk.sunset + NIGHT_MARGIN, dawn.sunrise - NIGHT_MARGIN
        if leaves <= dark < light <= lands:
            nights.append((dusk.sunset, dawn.sunrise))
    return tuple(nights)


def _departure(
    report: Any,
    row: dict[str, Any],
    route: Sequence[Point],
    curves: tuple[TideCurve | None, TideCurve | None],
    limits: TripLimits,
    first_departure: datetime,
) -> Departure:
    tz = first_departure.tzinfo
    leaves = report.departure_time.astimezone(tz)
    lands = report.arrival_time.astimezone(tz)
    start, end = route[0], route[-1]
    sun_out = sun_times(start.lat, start.lon, leaves.date(), tz)
    sun_in = sun_times(end.lat, end.lon, lands.date(), tz)
    gusts = [s.gust_kn for s in report.segments if s.gust_kn is not None]

    def said(code: str) -> str | None:
        return next((n["message"] for n in row["notices"] if n["code"] == code), None)

    def reading(rule: AccessRule | None, t: datetime, curve: TideCurve | None):
        return rule and read_access(
            rule, t, curve=curve, draught_m=limits.draught_m, hours_from=first_departure
        )

    return Departure(
        key=_instant(leaves, tz),
        departure=leaves,
        arrival=lands,
        duration_h=report.duration_h,
        level=row["level"],
        tws_max_kn=max((s.tws_kn for s in report.segments), default=None),
        gust_max_kn=max(gusts, default=None),
        chop=_chop(report, said(_AGAINST)),
        overpowered=said(_OVERPOWERED),
        stream_too_low=said(_TOO_LOW),
        stream_unknown=said(_UNKNOWN),
        nights_at_sea=_nights_at_sea(start, end, leaves, lands),
        stream=_strongest_stream(report, tz),
        departure_access=reading(limits.departure_access, leaves, curves[0]),
        arrival_access=reading(limits.arrival_access, lands, curves[1]),
        departs_at_night=night_departure(start.lat, start.lon, leaves),
        arrives_at_night=night_arrival(end.lat, end.lon, lands),
        sunrise=sun_out.sunrise if sun_out else None,
        sunset=sun_in.sunset if sun_in else None,
        left_after_sunset=sun_out.sunset
        if sun_out and sun_out.sunset and leaves > sun_out.sunset
        else None,
        lands_before_sunrise=sun_in.sunrise if sun_in and lands < sun_in.sunrise else None,
    )


def route_facts(
    reports: Sequence[Any],
    rows: Sequence[dict[str, Any]],
    route: Sequence[Point],
    *,
    curves: tuple[TideCurve | None, TideCurve | None],
    limits: TripLimits,
    first_departure: datetime,
) -> RouteFacts:
    """The facts of one route, for the model and for the card.

    ``rows``, one per report: its ``level``, its coded ``notices`` and its
    ``departure_tide`` / ``arrival_tide`` readings where an atlas gives one.
    """
    departures = [
        _departure(r, row, route, curves, limits, first_departure)
        for r, row in zip(reports, rows, strict=True)
    ]
    ends = tide_matters(curves)
    facts: TripFacts = trip_facts(
        departures, draught_m=limits.draught_m, night_ok=limits.night_ok, tidal=bool(ends)
    )
    card = card_view(
        departures,
        facts,
        warnings={
            d.key: [n["message"] for n in row["notices"] if n["code"] not in _SAID_BY_A_FACT]
            for d, row in zip(departures, rows, strict=True)
        },
        tides={
            d.key: (row.get("departure_tide"), row.get("arrival_tide"))
            for d, row in zip(departures, rows, strict=True)
        },
        draught_m=limits.draught_m,
        tidal=bool(ends),
    )
    payload = facts.payload(labels_of(departures))
    if ends and limits.nothing_said:
        # check_passage was skipped: the plan stands, and says what it lacks.
        payload["look_up_access"] = ends
    return RouteFacts(payload, card)


def single_payload(facts: RouteFacts) -> dict[str, Any]:
    """The facts of one departure: a list."""
    [own] = facts.payload["facts_by_departure"].values()
    return {
        "facts": own,
        **{
            k: v
            for k, v in facts.payload.items()
            if k in ("not_given", "not_checked", "look_up_access")
        },
    }
