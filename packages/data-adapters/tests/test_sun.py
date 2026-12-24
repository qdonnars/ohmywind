# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""Sunrise and sunset against published times, and the rule that says night."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

from openwind_data.sun import NIGHT_MARGIN, night_arrival, night_departure, sun_times

PARIS = ZoneInfo("Europe/Paris")
CET = timezone(timedelta(hours=1))
CEST = timezone(timedelta(hours=2))

SAINT_MALO = (48.648, -2.012)
RAZ_DE_SEIN = (48.04, -4.73)
REYKJAVIK = (64.15, -21.94)
TROMSO = (69.65, 18.96)

# US Naval Observatory, "Rise, Set, and Twilight for one day"
# (aa.usno.navy.mil/api/rstt/oneday), read on 22 December 2026 at these
# coordinates and offsets.
USNO = [
    ("Raz de Sein", RAZ_DE_SEIN, date(2026, 12, 23), CET, "23T09:07", "23T17:29"),
    ("Saint-Malo", SAINT_MALO, date(2026, 12, 23), CET, "23T08:59", "23T17:15"),
    ("Brest", (48.39, -4.49), date(2026, 6, 21), CEST, "21T06:17", "21T22:23"),
    ("Marseille", (43.3, 5.37), date(2026, 3, 20), CET, "20T06:42", "20T18:51"),
    ("Gibraltar", (36.14, -5.35), date(2026, 10, 1), CEST, "01T08:16", "01T20:05"),
    ("Bergen", (60.39, 5.32), date(2026, 6, 21), CEST, "21T04:10", "21T23:11"),
    # The sun sets four minutes past midnight: that sunset belongs to the
    # daylight of the 21st.
    ("Reykjavik", REYKJAVIK, date(2026, 6, 21), UTC, "21T02:55", "22T00:04"),
]


def _off_by(found: datetime, day: date, published: str) -> timedelta:
    expected = datetime.fromisoformat(f"{day:%Y-%m}-{published}").replace(tzinfo=found.tzinfo)
    return abs(found - expected)


class TestSunTimes:
    @pytest.mark.parametrize(
        ("point", "day", "tz", "sunrise", "sunset"), [c[1:] for c in USNO], ids=[c[0] for c in USNO]
    )
    def test_matches_the_published_almanac(self, point, day, tz, sunrise, sunset) -> None:
        sun = sun_times(*point, day, tz)
        assert sun is not None
        assert _off_by(sun.sunrise, day, sunrise) <= timedelta(minutes=2)
        assert _off_by(sun.sunset, day, sunset) <= timedelta(minutes=2)

    @pytest.mark.parametrize(
        ("point", "sunrise", "sunset"),
        [
            (RAZ_DE_SEIN, "23T09:06", "23T17:28"),
            # The times recorded with the Saint-Malo to Granville passage are
            # those of Granville, the arrival, 3 min off Saint-Malo's sunset.
            ((48.838, -1.603), "23T08:57", "23T17:12"),
        ],
    )
    def test_matches_the_times_recorded_with_real_passages(self, point, sunrise, sunset) -> None:
        day = date(2026, 12, 23)
        sun = sun_times(*point, day, PARIS)
        assert sun is not None
        assert _off_by(sun.sunrise, day, sunrise) <= timedelta(minutes=2)
        assert _off_by(sun.sunset, day, sunset) <= timedelta(minutes=2)

    def test_answers_in_the_zone_asked_for_to_the_minute(self) -> None:
        sun = sun_times(*SAINT_MALO, date(2026, 7, 14), PARIS)
        assert sun is not None
        for t in (sun.sunrise, sun.sunset):
            assert t.utcoffset() == timedelta(hours=2)
            assert (t.second, t.microsecond) == (0, 0)
            assert t.date() == date(2026, 7, 14)

    def test_the_day_is_the_one_of_the_zone_not_of_utc(self) -> None:
        # A zone twelve hours off its longitude still gets the daylight whose
        # noon falls on the day it named.
        auckland = ZoneInfo("Pacific/Auckland")
        sun = sun_times(-36.84, 174.76, date(2026, 12, 23), auckland)
        assert sun is not None
        assert sun.sunrise.date() == sun.sunset.date() == date(2026, 12, 23)
        assert sun.sunrise < sun.sunset

    @pytest.mark.parametrize("day", [date(2026, 6, 21), date(2026, 12, 21)])
    def test_none_under_the_midnight_sun_and_in_the_polar_night(self, day) -> None:
        assert sun_times(*TROMSO, day, PARIS) is None

    @pytest.mark.parametrize("lat", [90.0, -90.0])
    def test_the_poles_do_not_crash(self, lat) -> None:
        assert sun_times(lat, 0.0, date(2026, 6, 21), UTC) is None

    def test_every_day_of_the_year_has_an_ordered_pair_in_european_waters(self) -> None:
        for lat in (35.0, 48.0, 60.0, 65.0):
            for n in range(365):
                sun = sun_times(lat, -5.0, date(2026, 1, 1) + timedelta(days=n), UTC)
                assert sun is not None
                assert timedelta(hours=2) < sun.sunset - sun.sunrise < timedelta(hours=23)


@pytest.mark.parametrize("is_night", [night_departure, night_arrival])
class TestNight:
    @pytest.mark.parametrize(
        ("hour", "night"),
        [
            ("00:01", True),
            ("05:00", True),
            ("07:00", True),
            ("08:20", True),
            ("08:30", False),  # 29 min before sunrise
            ("12:00", False),
            ("17:45", False),  # 30 min after sunset
            ("17:55", True),
            ("23:00", True),
            ("23:59", True),
        ],
    )
    def test_a_december_day_in_saint_malo(self, is_night, hour, night) -> None:
        # Sunrise 08:59, sunset 17:15.
        t = datetime.fromisoformat(f"2026-12-23T{hour}+01:00")
        assert is_night(*SAINT_MALO, t) is night

    def test_the_margin_is_35_minutes_on_each_side(self, is_night) -> None:
        sun = sun_times(*SAINT_MALO, date(2026, 12, 23), CET)
        assert sun is not None
        minute = timedelta(minutes=1)
        assert not is_night(*SAINT_MALO, sun.sunrise - NIGHT_MARGIN + minute)
        assert is_night(*SAINT_MALO, sun.sunrise - NIGHT_MARGIN - minute)
        assert not is_night(*SAINT_MALO, sun.sunset + NIGHT_MARGIN - minute)
        assert is_night(*SAINT_MALO, sun.sunset + NIGHT_MARGIN + minute)

    def test_the_zone_of_the_instant_does_not_matter(self, is_night) -> None:
        for hour in range(24):
            t = datetime(2026, 7, 14, hour, tzinfo=UTC)
            assert is_night(*SAINT_MALO, t) is is_night(*SAINT_MALO, t.astimezone(CEST))

    def test_never_night_under_the_midnight_sun(self, is_night) -> None:
        for hour in range(24):
            assert not is_night(*TROMSO, datetime(2026, 6, 21, hour, tzinfo=UTC))

    def test_always_night_in_the_polar_night(self, is_night) -> None:
        for hour in range(24):
            assert is_night(*TROMSO, datetime(2026, 12, 21, hour, tzinfo=UTC))

    def test_a_sunset_past_midnight_and_margins_that_meet(self, is_night) -> None:
        # Mid-June in Reykjavik the sun sets at 00:04 and rises at 02:55: the
        # night is what the two margins leave, from 00:39 to 02:20. A sunset
        # past midnight must be read from the daylight of the day before.
        assert not is_night(*REYKJAVIK, datetime(2026, 6, 22, 0, 30, tzinfo=UTC))
        assert is_night(*REYKJAVIK, datetime(2026, 6, 22, 1, 30, tzinfo=UTC))
        assert not is_night(*REYKJAVIK, datetime(2026, 6, 22, 2, 30, tzinfo=UTC))
        # At 65.7° N the sun is down for less than the two margins.
        for minute in range(0, 24 * 60, 10):
            t = datetime(2026, 6, 21, tzinfo=UTC) + timedelta(minutes=minute)
            assert not is_night(65.7, -18.1, t)

    def test_a_naive_instant_is_refused(self, is_night) -> None:
        with pytest.raises(ValueError, match="timezone-aware"):
            is_night(*SAINT_MALO, datetime(2026, 12, 23, 7))
