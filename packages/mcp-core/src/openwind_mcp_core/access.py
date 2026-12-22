# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""A harbour's access rule, as the assistant found it, against the water height.

The server holds no list of harbours and no rule: the assistant looks the rule
up, or the user states it, and it comes in with its source. This module only
compares it with the tide at the time of a departure or an arrival, and says
what is left, what is missing, or when the access opens again. It never says
whether to go.

A rule takes one of four forms, the ones harbours publish:

- ``sill_m``: a sill, by its height above chart datum. The draught is added.
- ``min_tide_m``: the water height the harbour opens at, for
  ``for_draught_m`` when the harbour states one.
- ``high_water``: so many minutes before and after high water.
- ``open``: the opening hours published for the day of the first departure.

Pure: no I/O, no clock.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, time, timedelta, tzinfo
from typing import Annotated, Any, NotRequired, TypedDict
from urllib.parse import urlsplit

from openwind_data.currents.tide_facts import TideCurve
from pydantic import Field

# How close to the limit the predicted water height stops deciding. The
# atlases are good to about 30 cm at best, and count neither the pressure nor
# the wind (docs/design/CONTRAT-moteur-mcp.md).
HEIGHT_ACCURACY_M = 0.30

DRAUGHT_MAX_M = 10.0
_HEIGHT_BOUNDS_M = (-5.0, 20.0)
_FORMS = ("sill_m", "min_tide_m", "high_water", "open")


class HighWaterWindow(TypedDict):
    before_min: Annotated[int, Field(description="Minutes before high water the access opens.")]
    after_min: Annotated[int, Field(description="Minutes after high water the access closes.")]


class HarbourAccess(TypedDict):
    """A harbour's access rule, found on the web or stated by the user, never made up.

    Give ``source`` and exactly one of ``sill_m``, ``min_tide_m``,
    ``high_water``, ``open``. Copy the rule as published: the server adds the
    draught and the hour of high water itself. If the rule is unclear, leave
    the argument out and tell the user.
    """

    source: Annotated[
        str,
        Field(description="Where the rule comes from: the page's URL, or 'user' if they said it."),
    ]
    name: NotRequired[Annotated[str, Field(description="Harbour name, e.g. 'Bas-Sablons'.")]]
    sill_m: NotRequired[
        Annotated[
            float,
            Field(description="Height of the sill above chart datum in metres, draught excluded."),
        ]
    ]
    min_tide_m: NotRequired[
        Annotated[
            float,
            Field(description="Water height above chart datum from which the harbour is open."),
        ]
    ]
    high_water: NotRequired[
        Annotated[
            HighWaterWindow,
            Field(description="Access around high water: '2h30 before to 2h20 after' is 150, 140."),
        ]
    ]
    open: NotRequired[
        Annotated[
            list[list[str]],
            Field(
                description="Opening hours published for the day of departure, local time: "
                "[['03:50', '10:20'], ['16:10', '22:40']]."
            ),
        ]
    ]
    for_draught_m: NotRequired[
        Annotated[
            float | None,
            Field(description="Draught the rule is published for, with min_tide_m or high_water."),
        ]
    ]


@dataclass(frozen=True, slots=True)
class AccessRule:
    source: str
    name: str | None = None
    sill_m: float | None = None
    min_tide_m: float | None = None
    high_water: tuple[timedelta, timedelta] | None = None
    open: tuple[tuple[time, time], ...] | None = None
    for_draught_m: float | None = None

    @property
    def source_label(self) -> str:
        """The source as a reader sees it: the site of a URL, else the text itself."""
        raw = self.source
        host = urlsplit(raw if "://" in raw else f"//{raw}").hostname or ""
        if "." in host and " " not in raw:
            return host.removeprefix("www.")
        return raw


@dataclass(frozen=True, slots=True)
class AccessReading:
    """The rule at one moment.

    ``status``: ``"open"``, ``"short"`` (a height rule, water is missing),
    ``"closed"`` (an hours rule, outside them) or ``"unknown"`` with its
    ``reason``. ``margin_m`` is the water left above what the rule asks for,
    negative when it is missing. Without a draught a sill gives only
    ``over_sill_m``, the water above it.
    """

    rule: AccessRule
    status: str
    height_m: float | None = None
    needed_m: float | None = None
    margin_m: float | None = None
    over_sill_m: float | None = None
    rising: bool | None = None
    opens_at: datetime | None = None
    reason: str | None = None

    @property
    def is_close_call(self) -> bool:
        """The limit is within the accuracy of the prediction, either way."""
        return self.margin_m is not None and abs(self.margin_m) < HEIGHT_ACCURACY_M


def parse_draught(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int | float) or not math.isfinite(value):
        raise ValueError(f"draught_m must be a number of metres, got {value!r}")
    if not 0.0 < value <= DRAUGHT_MAX_M:
        raise ValueError(f"draught_m must be in (0, {DRAUGHT_MAX_M:g}] m, got {value}")
    return float(value)


def parse_access(raw: Any, argument: str) -> AccessRule | None:
    """Read ``departure_access`` or ``arrival_access``, refusing what is unclear."""
    if raw is None:
        return None
    if not isinstance(raw, Mapping):
        raise ValueError(f"{argument} must be an object")
    source = raw.get("source")
    if not isinstance(source, str) or not source.strip():
        raise ValueError(
            f"{argument} needs its source: the page the rule was read on, or 'user' if they "
            "stated it. Without one, leave the argument out."
        )
    given = [k for k in _FORMS if raw.get(k) is not None]
    if len(given) != 1:
        raise ValueError(
            f"{argument} takes exactly one of {', '.join(_FORMS)}, got {given or 'none'}"
        )
    name = raw.get("name")
    if name is not None and not isinstance(name, str):
        raise ValueError(f"{argument}.name must be a string")
    for_draught = parse_draught(raw.get("for_draught_m"))
    form = given[0]
    value = raw[form]
    fields: dict[str, Any] = {}
    if form in ("sill_m", "min_tide_m"):
        fields[form] = _height(value, f"{argument}.{form}")
    elif form == "high_water":
        fields[form] = _around_high_water(value, f"{argument}.high_water")
    else:
        fields[form] = _opening_hours(value, f"{argument}.open")
    return AccessRule(
        source=source.strip()[:300],
        name=(name or "").strip()[:60] or None,
        for_draught_m=for_draught if form in ("min_tide_m", "high_water") else None,
        **fields,
    )


def _height(value: Any, where: str) -> float:
    low, high = _HEIGHT_BOUNDS_M
    if (
        isinstance(value, bool)
        or not isinstance(value, int | float)
        or not math.isfinite(value)
        or not low <= value <= high
    ):
        raise ValueError(f"{where} must be a height in metres within [{low:g}, {high:g}]")
    return float(value)


def _around_high_water(value: Any, where: str) -> tuple[timedelta, timedelta]:
    if not isinstance(value, Mapping):
        raise ValueError(f"{where} must be {{'before_min': ..., 'after_min': ...}}")
    out = []
    for key in ("before_min", "after_min"):
        minutes = value.get(key)
        if (
            isinstance(minutes, bool)
            or not isinstance(minutes, int | float)
            or not 0 <= minutes <= 720
        ):
            raise ValueError(f"{where}.{key} must be minutes within [0, 720]")
        out.append(timedelta(minutes=minutes))
    return out[0], out[1]


def _opening_hours(value: Any, where: str) -> tuple[tuple[time, time], ...]:
    if not isinstance(value, list) or not 1 <= len(value) <= 6:
        raise ValueError(f"{where} must list one to six ['HH:MM', 'HH:MM'] pairs")
    out = []
    for pair in value:
        try:
            start, end = pair
            out.append((time.fromisoformat(start), time.fromisoformat(end)))
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{where} must list ['HH:MM', 'HH:MM'] pairs, got {pair!r}") from exc
        if out[-1][0].tzinfo or out[-1][1].tzinfo:
            raise ValueError(f"{where} takes local hours, without an offset")
    return tuple(out)


def read_access(
    rule: AccessRule,
    t: datetime,
    *,
    curve: TideCurve | None,
    draught_m: float | None,
    hours_from: datetime,
) -> AccessReading:
    """Compare ``rule`` with the water at ``t``.

    ``curve`` is the predicted height at that end, ``None`` when no source
    gives one. ``hours_from`` is the first departure: opening hours are those
    of its local day, and say nothing about another one.
    """
    if rule.open is not None:
        return _read_hours(rule, rule.open, t, hours_from)
    if curve is None or not curve.covers(t):
        return AccessReading(rule, "unknown", reason="no_height")
    if rule.high_water is not None:
        return _read_high_water(rule, rule.high_water, t, curve, draught_m)
    # A harbour rule is a height above chart datum. A curve around mean sea
    # level is metres away from it, so it is not compared at all.
    if curve.datum != "ZH":
        return AccessReading(rule, "unknown", reason="no_chart_datum")
    height = curve.height_at(t)
    rising = curve.height_at(min(t + timedelta(minutes=10), curve.times[-1])) > height
    if rule.sill_m is not None:
        over = height - rule.sill_m
        if draught_m is None:
            short = over < 0
            return AccessReading(
                rule,
                "short" if short else "open",
                height_m=height,
                over_sill_m=over,
                rising=rising,
                opens_at=_reaches(curve, t, rule.sill_m) if short else None,
            )
        needed = rule.sill_m + draught_m
    else:
        assert rule.min_tide_m is not None
        needed = rule.min_tide_m
        over = None
        # A deeper boat needs that much more water. A shallower one does not
        # open the gate earlier: the published height stays the floor.
        if draught_m is not None and rule.for_draught_m is not None:
            needed += max(0.0, draught_m - rule.for_draught_m)
    margin = height - needed
    return AccessReading(
        rule,
        "open" if margin >= 0 else "short",
        height_m=height,
        needed_m=needed,
        margin_m=margin,
        over_sill_m=over,
        rising=rising,
        opens_at=_reaches(curve, t, needed) if margin < 0 else None,
    )


def _reaches(curve: TideCurve, after: datetime, level: float) -> datetime | None:
    """The first moment after ``after`` the water reaches ``level``, or None on this curve."""
    previous = (after, curve.height_at(after))
    for t in curve.times:
        if t <= after:
            continue
        h = curve.height_at(t)
        if h >= level:
            t0, h0 = previous
            share = 1.0 if h == h0 else (level - h0) / (h - h0)
            return t0 + (t - t0) * min(1.0, max(0.0, share))
        previous = (t, h)
    return None


def _read_high_water(
    rule: AccessRule,
    around: tuple[timedelta, timedelta],
    t: datetime,
    curve: TideCurve,
    draught_m: float | None,
) -> AccessReading:
    if rule.for_draught_m is not None and draught_m is not None and draught_m > rule.for_draught_m:
        # The hours are for a shallower boat, and only the harbour can say
        # how much shorter they are for this one.
        return AccessReading(rule, "unknown", reason="deeper_than_rule")
    before, after = around
    windows = [(e.time - before, e.time + after) for e in curve.extremes if e.kind == "high"]
    if not windows:
        return AccessReading(rule, "unknown", reason="no_height")
    if any(start <= t <= end for start, end in windows):
        return AccessReading(rule, "open")
    return AccessReading(
        rule, "closed", opens_at=next((start for start, _ in windows if start > t), None)
    )


def _read_hours(
    rule: AccessRule, hours: tuple[tuple[time, time], ...], t: datetime, hours_from: datetime
) -> AccessReading:
    tz: tzinfo | None = hours_from.tzinfo
    day = hours_from.date()
    windows = []
    for start, end in hours:
        opens = datetime.combine(day, start, tzinfo=tz)
        closes = datetime.combine(day, end, tzinfo=tz)
        if closes <= opens:
            closes += timedelta(days=1)
        windows.append((opens, closes))
    windows.sort()
    local = t.astimezone(tz)
    if any(opens <= local <= closes for opens, closes in windows):
        return AccessReading(rule, "open")
    if local.date() != day:
        return AccessReading(rule, "unknown", reason="other_day")
    return AccessReading(
        rule, "closed", opens_at=next((opens for opens, _ in windows if opens > local), None)
    )
