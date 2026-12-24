# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""Sunrise, sunset, and whether a departure or an arrival is at night.

Pure arithmetic, no ephemeris file and no dependency: the low-precision solar
position of Meeus (*Astronomical Algorithms*, ch. 25), the one NOAA's solar
calculator uses, good to well under a minute at sailing latitudes. Checked
against the US Naval Observatory's published times in ``test_sun.py``.

Sunrise and sunset are the almanac's: the upper limb on a sea-level horizon
under standard refraction, the sun's centre 0.833° below it. A coast that
hides the sun, or the weather, is not in there.

A departure or an arrival is at night outside daylight widened by
``NIGHT_MARGIN`` on each side: more than 35 minutes before sunrise or after
sunset, about civil twilight on French coasts in winter. These are facts for a
client to state, never a judgement on sailing at night.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta, tzinfo

# How long before sunrise and after sunset one still sees well enough for the
# hour not to be called night.
NIGHT_MARGIN = timedelta(minutes=35)

# Altitude of the sun's centre at sunrise and sunset: 34' of refraction plus
# 16' of semi-diameter.
_HORIZON_DEG = -0.833

_J2000 = datetime(2000, 1, 1, 12, tzinfo=UTC)
_HALF_DAY = timedelta(hours=12)
_DAY = timedelta(days=1)


@dataclass(frozen=True, slots=True)
class SunTimes:
    """Sunrise and sunset of one day, to the minute, in the zone asked for."""

    sunrise: datetime
    sunset: datetime


def _solar_position(t: datetime) -> tuple[float, float]:
    """The sun's declination (radians) and the equation of time (minutes) at ``t``."""
    c = (t - _J2000).total_seconds() / 86400.0 / 36525.0  # Julian centuries
    mean_long = math.radians((280.46646 + c * (36000.76983 + c * 0.0003032)) % 360.0)
    anomaly = math.radians((357.52911 + c * (35999.05029 - c * 0.0001537)) % 360.0)
    ecc = 0.016708634 - c * (0.000042037 + c * 0.0000001267)
    centre = math.radians(
        math.sin(anomaly) * (1.914602 - c * (0.004817 + c * 0.000014))
        + math.sin(2 * anomaly) * (0.019993 - c * 0.000101)
        + math.sin(3 * anomaly) * 0.000289
    )
    node = math.radians(125.04 - 1934.136 * c)
    apparent_long = mean_long + centre - math.radians(0.00569 + 0.00478 * math.sin(node))
    obliquity = math.radians(23.439291 - 0.0130042 * c + 0.00256 * math.cos(node))
    declination = math.asin(math.sin(obliquity) * math.sin(apparent_long))
    y = math.tan(obliquity / 2) ** 2
    equation = (
        y * math.sin(2 * mean_long)
        - 2 * ecc * math.sin(anomaly)
        + 4 * ecc * y * math.sin(anomaly) * math.cos(2 * mean_long)
        - 0.5 * y * y * math.sin(4 * mean_long)
        - 1.25 * ecc * ecc * math.sin(2 * anomaly)
    )
    return declination, math.degrees(equation) * 4.0


def _solar_noon(lon: float, near: datetime) -> datetime:
    """The passage of the sun at the meridian closest to ``near``, in UTC."""
    near = near.astimezone(UTC)
    _, equation = _solar_position(near)
    midnight = datetime.combine(near.date(), time(0), UTC)
    noon = midnight + timedelta(minutes=720.0 - 4.0 * lon - equation)
    # The meridian passage of the UTC date can sit most of a day away.
    return noon + round((near - noon) / _DAY) * _DAY


def _half_day_angle(lat: float, t: datetime) -> float:
    """Cosine of the hour angle at which the sun meets the horizon.

    Above 1 the sun stays below the horizon, under -1 it stays above.
    """
    # At the pole itself the hour angle has no meaning; a hair off it does.
    phi = math.radians(max(-89.9, min(89.9, lat)))
    declination, _ = _solar_position(t)
    return (math.sin(math.radians(_HORIZON_DEG)) - math.sin(phi) * math.sin(declination)) / (
        math.cos(phi) * math.cos(declination)
    )


def _crossing(lat: float, noon: datetime, side: int) -> datetime | None:
    """Sunrise (``side`` -1) or sunset (+1) around ``noon``; ``None`` without one."""
    t = noon
    # The sun moves in declination between noon and the crossing: read it
    # again at the hour found. Three rounds settle to the second.
    for _ in range(3):
        cos_h = _half_day_angle(lat, t)
        if not -1.0 <= cos_h <= 1.0:
            return None
        t = noon + side * timedelta(hours=math.degrees(math.acos(cos_h)) / 15.0)
    return t


def _to_minute(t: datetime, tz: tzinfo) -> datetime:
    return (t + timedelta(seconds=30)).astimezone(tz).replace(second=0, microsecond=0)


def sun_times(lat: float, lon: float, day: date, tz: tzinfo) -> SunTimes | None:
    """Sunrise and sunset at a point on ``day``, a calendar day of ``tz``.

    ``None`` when the sun does not rise or does not set that day (midnight
    sun, polar night). The two times are those of one daylight, the one whose
    noon falls on ``day``: in an Icelandic June the sunset is a few minutes
    past midnight, and carries the next day's date.
    """
    noon = _solar_noon(lon, datetime.combine(day, time(12), tz))
    sunrise, sunset = _crossing(lat, noon, -1), _crossing(lat, noon, +1)
    if sunrise is None or sunset is None:
        return None
    return SunTimes(sunrise=_to_minute(sunrise, tz), sunset=_to_minute(sunset, tz))


def _is_night(lat: float, lon: float, t: datetime) -> bool:
    """Whether ``t`` falls outside every daylight widened by ``NIGHT_MARGIN``.

    The daylights of the day before and the day after count too: near
    midnight in a northern June, the margin of one reaches the next. Under
    the midnight sun it is never night; in the polar night it always is, noon
    included, for want of a sunrise to measure the margin from.
    """
    if t.tzinfo is None:
        raise ValueError("t must be timezone-aware")
    nearest = _solar_noon(lon, t)
    for noon in (nearest - _DAY, nearest, nearest + _DAY):
        sunrise, sunset = _crossing(lat, noon, -1), _crossing(lat, noon, +1)
        if (sunrise is None or sunset is None) and _half_day_angle(lat, noon) > 1.0:
            continue
        start = sunrise if sunrise is not None else noon - _HALF_DAY
        end = sunset if sunset is not None else noon + _HALF_DAY
        if start - NIGHT_MARGIN <= t <= end + NIGHT_MARGIN:
            return False
    return True


def night_departure(lat: float, lon: float, t: datetime) -> bool:
    """Whether leaving ``(lat, lon)`` at ``t`` is leaving at night.

    More than ``NIGHT_MARGIN`` before sunrise or after sunset: 07:00 in
    December is, and so is 23:00.
    """
    return _is_night(lat, lon, t)


def night_arrival(lat: float, lon: float, t: datetime) -> bool:
    """Whether reaching ``(lat, lon)`` at ``t`` is arriving at night.

    The rule of ``night_departure``, under its own name: an arrival is mostly
    late, but one at 05:00 is at night as well.
    """
    return _is_night(lat, lon, t)
